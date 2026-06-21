# Tailscale Setup and Secure Access Walkthrough

This document covers installing Tailscale on the Ubuntu AI server and on client devices, then accessing the stack securely from anywhere.

---

## What Tailscale Does (and Why It Matters)

Tailscale creates an encrypted peer-to-peer mesh network (a "tailnet") between your devices. Once a device joins your tailnet, it gets a stable virtual IP address in the `100.64.0.0/10` range and an optional DNS hostname via MagicDNS.

Connections between nodes use WireGuard tunnels — fast, modern, and audited. When direct peer-to-peer isn't possible (e.g., both devices are behind strict NAT), Tailscale routes traffic through its DERP relay servers. Either way, only nodes that have authenticated to your tailnet can reach your services.

For this homelab:

- The Ubuntu server runs a Tailscale client and receives a stable Tailscale IP (e.g., `100.64.10.5`).
- Every device you want to connect (laptop, phone, desktop) also runs a Tailscale client.
- Traffic from your devices to Open WebUI travels through the Tailscale tunnel.
- The server's external network interface never opens an inbound port to the internet.

---

## Step 1: Create a Tailscale Account

1. Go to [login.tailscale.com](https://login.tailscale.com/start) and sign up with a Google, GitHub, or Microsoft account.
2. You will be taken to the Tailscale admin console. You don't need to configure anything yet.

---

## Step 2: Install Tailscale on the Ubuntu Server

SSH into your Ubuntu server and run:

```bash
# Download and run the official install script
curl -fsSL https://tailscale.com/install.sh | sh

# Bring up the Tailscale interface and authenticate.
# This prints a URL — open it in a browser and log in with your Tailscale account.
sudo tailscale up

# Confirm the node is authenticated and has a Tailscale IP
tailscale ip -4
# Example output: 100.64.10.5

# Check overall status
tailscale status
```

After `tailscale up`, the device appears in your Tailscale admin console at [login.tailscale.com/admin/machines](https://login.tailscale.com/admin/machines).

### Make Tailscale Start on Boot

The install script enables the `tailscaled` systemd service automatically. Confirm it:

```bash
sudo systemctl is-enabled tailscaled
# Expected output: enabled

sudo systemctl status tailscaled
# Should show: Active: active (running)
```

---

## Step 3: (Recommended) Enable MagicDNS

MagicDNS assigns stable DNS hostnames to your nodes so you don't need to remember IPs.

1. In the Tailscale admin console, go to **DNS**.
2. Enable **MagicDNS**.
3. Your server's hostname (e.g., `ai-server`) becomes reachable at `ai-server.<tailnet-name>.ts.net` from any node in your tailnet.

With MagicDNS, you can bookmark `http://ai-server:3000` or `http://ai-server.<tailnet-name>.ts.net:3000` — it resolves correctly from any connected device.

---

## Step 4: Install Tailscale on Client Devices

Install the Tailscale client on every device you want to use to connect:

| Platform | Install |
|---|---|
| **macOS** | [App Store](https://apps.apple.com/us/app/tailscale/id1475387142) or `brew install tailscale` |
| **Windows** | [tailscale.com/download](https://tailscale.com/download) |
| **iOS** | App Store |
| **Android** | Play Store |
| **Linux** | `curl -fsSL https://tailscale.com/install.sh \| sh` |

On each device, open the Tailscale app and sign in with the same account you used on the server. The device joins your tailnet and can immediately reach the server by its Tailscale IP.

---

## Step 5: (Optional) Harden Firewall on the Server

By default, Docker binds port 3000 to `0.0.0.0` — all interfaces. On a machine with a public IP, this means port 3000 would be reachable from the internet if your upstream firewall allows it.

To restrict port 3000 to only the Tailscale network interface (`tailscale0`):

```bash
# Install ufw if not present
sudo apt-get install -y ufw

# Allow SSH so you don't lock yourself out
sudo ufw allow ssh

# Allow Open WebUI only from the Tailscale interface
sudo ufw allow in on tailscale0 to any port 3000 proto tcp

# Deny all other inbound traffic on port 3000
sudo ufw deny 3000/tcp

# Enable the firewall
sudo ufw enable

# Verify rules
sudo ufw status verbose
```

> **Note:** If your host is behind a home router (which performs NAT and already blocks inbound connections), this step is belt-and-suspenders hardening. It becomes essential if the server ever has a public IP directly assigned to it (e.g., a VPS or cloud instance).

---

## Step 6: Verify End-to-End Access

From a connected client device:

1. Open a terminal and ping the server's Tailscale IP:

   ```bash
   ping 100.64.10.5
   # or if MagicDNS is on:
   ping ai-server
   ```

2. Open a browser and navigate to:

   ```
   http://100.64.10.5:3000
   ```

   You should see the Open WebUI login or chat interface.

3. Log in, select a model, and send a message to confirm inference is working.

---

## Tailscale ACLs (Access Control Lists)

By default, all nodes in a tailnet can reach all other nodes on all ports. For a personal homelab this is usually fine. If you share your tailnet with others or want tighter control, add ACL rules in the admin console under **Access Controls**.

Example: allow only your laptop to reach the AI server on port 3000:

```json
{
  "acls": [
    {
      "action": "accept",
      "src": ["tag:client"],
      "dst": ["tag:ai-server:3000"]
    }
  ],
  "tagOwners": {
    "tag:ai-server": ["autogroup:admin"],
    "tag:client":    ["autogroup:admin"]
  }
}
```

Tag nodes in the admin console under **Machines**, then assign the tags in the ACL JSON above.

---

## Troubleshooting

### Cannot reach the server from a client device

```bash
# On the server — confirm Tailscale is up and authenticated
tailscale status

# On the client — confirm the server node appears in the peer list
tailscale status

# Ping the server over Tailscale
ping <tailscale-ip>
```

### Open WebUI returns "connection refused"

```bash
# On the server — confirm the Docker containers are running
docker compose ps

# Check the logs for startup errors
docker compose logs open-webui
docker compose logs ollama

# Confirm port 3000 is listening
ss -tlnp | grep 3000
```

### Models are slow (CPU inference)

CPU inference for models larger than 3B parameters will be slow — several seconds per token is normal on most CPUs. Options:

1. Use a smaller model: `ollama pull tinyllama` or `ollama pull phi3:mini`
2. Enable GPU passthrough in `docker-compose.yml` if you have an NVIDIA GPU
3. Use 4-bit quantized models: `ollama pull llama3.2:3b-instruct-q4_K_M`

### Tailscale stops working after reboot

```bash
sudo systemctl restart tailscaled
tailscale status
```

If `tailscaled` is not enabled on boot:

```bash
sudo systemctl enable tailscaled
```
