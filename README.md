# Homelab AI Server

A self-hosted AI inference stack running on bare-metal Ubuntu Linux. Ollama serves local LLMs and Open WebUI provides a browser-based chat interface — all accessed securely from any device over a [Tailscale](https://tailscale.com) mesh VPN. **No ports are exposed to the public internet.**

This project demonstrates hands-on skills in:

- Linux server administration (Ubuntu, systemd, package management)
- Docker and Docker Compose (multi-service stacks, named volumes, GPU passthrough)
- Networking fundamentals (subnets, DNS, port binding, firewall policy)
- Zero-trust / VPN access (Tailscale MagicDNS, ACLs)
- Self-hosting and infrastructure-as-code principles
- Running local large language models (LLM inference, model management)

---

## Architecture

```
┌─────────────────────────────────────────────────────────────────────┐
│                        TAILSCALE MESH VPN                           │
│                    (100.64.0.0/10 address space)                    │
│                                                                     │
│   ┌──────────────────────┐         ┌─────────────────────────────┐ │
│   │   Laptop / Phone     │         │      Ubuntu AI Server       │ │
│   │  (any device)        │ ──────► │  Tailscale IP: 100.x.x.x   │ │
│   │  Tailscale client    │  :3000  │                             │ │
│   └──────────────────────┘         │  ┌─────────────────────┐   │ │
│                                    │  │   Docker Engine     │   │ │
│   ┌──────────────────────┐         │  │                     │   │ │
│   │   Desktop PC         │ ──────► │  │  ┌───────────────┐  │   │ │
│   │  (any device)        │  :3000  │  │  │  open-webui   │  │   │ │
│   │  Tailscale client    │         │  │  │  :3000        │  │   │ │
│   └──────────────────────┘         │  │  └──────┬────────┘  │   │ │
│                                    │  │         │ :11434    │   │ │
│                                    │  │  ┌──────▼────────┐  │   │ │
│                                    │  │  │    ollama     │  │   │ │
│                                    │  │  │  :11434       │  │   │ │
│                                    │  │  └───────────────┘  │   │ │
│                                    │  │                     │   │ │
│                                    │  │  Named Volume:      │   │ │
│                                    │  │  ollama-data        │   │ │
│                                    │  └─────────────────────┘   │ │
│                                    └─────────────────────────────┘ │
└─────────────────────────────────────────────────────────────────────┘

                   PUBLIC INTERNET
              ╳ No ports forwarded ╳
              ╳ No inbound firewall ╳
              ╳ No dynamic DNS      ╳
```

Traffic between clients and the server travels over an encrypted Tailscale tunnel. The Ubuntu host's external network interface never needs to accept an inbound connection from the internet.

The same topology rendered as a flow diagram:

```mermaid
flowchart LR
    subgraph clients["Client devices"]
        C["Laptop / Phone / Desktop<br/>Tailscale client"]
    end

    subgraph mesh["Tailscale mesh VPN<br/>(WireGuard · zero-trust · 100.64.0.0/10)"]
        direction LR
        C -->|"encrypted tunnel<br/>:3000"| HOST
    end

    subgraph HOST["Ubuntu host"]
        direction TB
        subgraph docker["Docker Engine"]
            direction TB
            WEBUI["open-webui<br/>host :3000 → container :8080"]
            OLLAMA["ollama<br/>:11434 (bound 127.0.0.1)<br/>GPU inference via host GPU"]
            WEBUI -->|"OLLAMA_BASE_URL<br/>http://ollama:11434"| OLLAMA
        end
        GPU(["Host NVIDIA GPU<br/>(passthrough)"])
        VOL1[("ollama-data<br/>named volume")]
        VOL2[("open-webui-data<br/>named volume")]
        OLLAMA -.->|"GPU passthrough"| GPU
        OLLAMA -.->|"/root/.ollama"| VOL1
        WEBUI -.->|"/app/backend/data"| VOL2
    end

    INET(["Public internet<br/>no ports forwarded"])
    INET -. "✗ blocked — no inbound" .-> HOST
```

**Components:**

- **Client device** — any laptop, phone, or desktop running the Tailscale client; reaches the stack only after authenticating to the tailnet.
- **Tailscale mesh** — WireGuard-based, zero-trust overlay network. Nodes get a stable `100.64.0.0/10` IP and connect over an encrypted, outbound-only tunnel — no router port-forwarding or dynamic DNS.
- **Ubuntu host** — bare-metal Linux server running Docker Engine; its external interface never accepts an inbound connection from the public internet.
- **`ollama`** — LLM inference engine. API on port `11434`, bound to `127.0.0.1` so it is reachable only from inside the Docker network. Uses the host's NVIDIA GPU via GPU passthrough and persists downloaded models to the `ollama-data` volume (`/root/.ollama`).
- **`open-webui`** — browser-based chat frontend. Host port `3000` maps to container port `8080`; talks to Ollama over the Docker bridge via `OLLAMA_BASE_URL=http://ollama:11434`. User accounts, chat history, and settings persist to the `open-webui-data` volume.

---

## Why Tailscale Instead of Port-Forwarding

The traditional homelab approach is to forward a port on your router (e.g., TCP 3000 → internal server IP) and use a dynamic DNS service to track your ISP's changing public IP. This works, but it has serious downsides:

| Concern | Port-Forwarding | Tailscale |
|---|---|---|  
| **Exposure surface** | Service directly reachable from the entire internet | Only reachable by authenticated Tailscale nodes |
| **Auth layer** | Application login only (or none) | Device auth + optional MFA via identity provider |
| **ISP dependency** | Breaks when public IP changes; many ISPs block port 80/443 | Works on any network, including CGNAT and IPv6-only |
| **Firewall config** | Must open inbound holes; easy to misconfigure | Outbound-only connections; firewall stays closed |
| **Credential risk** | Brute-force / credential-stuffing attacks on exposed port | No publicly routable address to attack |
| **Setup complexity** | Router config + DDNS + TLS cert management | One `curl | sh` install per node |

Tailscale is built on WireGuard, a modern audited VPN protocol. Each node authenticates with your identity provider (Google, GitHub, Microsoft, etc.) and receives a stable virtual IP in the `100.64.0.0/10` range. MagicDNS optionally assigns stable hostnames (`ai-server.tailnet-name.ts.net`) so you never manage IPs manually.

For a homelab AI server — where the web UI has no built-in authentication and models may process private data — keeping the service off the public internet is the correct default.

---

## Hardware Notes

This setup runs on modest consumer hardware. Minimum recommended specs:

| Component | Minimum | Recommended |
|---|---|---|
| CPU | 4-core x86-64 | 6+ cores |
| RAM | 8 GB | 16–32 GB |
| Storage | 50 GB free | 200 GB+ SSD |
| GPU | None (CPU inference) | NVIDIA GPU with 8 GB+ VRAM |
| OS | Ubuntu 22.04 LTS | Ubuntu 24.04 LTS |

CPU-only inference works fine for smaller models (7B parameters). An NVIDIA GPU with 8 GB VRAM allows running 7B models at full speed and 13B models with quantization. See the GPU section in `docker-compose.yml`.

---

## Prerequisites

- Ubuntu 22.04 or 24.04 (server or desktop) with a static LAN IP or reserved DHCP lease
- A free [Tailscale account](https://login.tailscale.com/start)
- Docker Engine and Docker Compose v2 installed
- (Optional) NVIDIA GPU with the NVIDIA Container Toolkit installed for GPU acceleration

---

## Quick Start

### 1. Install Docker

```bash
# Install Docker Engine from Docker's official repository
curl -fsSL https://get.docker.com | sudo sh

# Add your user to the docker group so you don't need sudo for every command
sudo usermod -aG docker $USER

# Log out and back in for the group change to take effect, then verify
docker run --rm hello-world
```

### 2. (Optional) Install NVIDIA Container Toolkit for GPU Support

Skip this section if you are running CPU-only inference.

```bash
# Add the NVIDIA Container Toolkit repository
curl -fsSL https://nvidia.github.io/libnvidia-container/gpgkey \
  | sudo gpg --dearmor -o /usr/share/keyrings/nvidia-container-toolkit-keyring.gpg

curl -s -L https://nvidia.github.io/libnvidia-container/stable/deb/nvidia-container-toolkit.list \
  | sed 's#deb https://#deb [signed-by=/usr/share/keyrings/nvidia-container-toolkit-keyring.gpg] https://#g' \
  | sudo tee /etc/apt/sources.list.d/nvidia-container-toolkit.list

sudo apt-get update
sudo apt-get install -y nvidia-container-toolkit

# Configure the Docker daemon to use the NVIDIA runtime
sudo nvidia-ctk runtime configure --runtime=docker
sudo systemctl restart docker

# Verify Docker can see your GPU
docker run --rm --gpus all nvidia/cuda:12.3.0-base-ubuntu22.04 nvidia-smi
```

### 3. Clone This Repo and Configure

```bash
git clone https://github.com/shurugiken/homelab.git
cd homelab

# Copy the example environment file and edit as needed
cp .env.example .env
nano .env
```

### 4. Install Tailscale and Join Your Network

See [SETUP.md](SETUP.md) for the full Tailscale walkthrough.

### 5. Start the Stack

```bash
# Pull images and start services in the background
docker compose up -d

# Follow logs to confirm both services started cleanly
docker compose logs -f
```

Once running, open a browser on any Tailscale-connected device and navigate to:

```
http://<tailscale-ip-of-server>:3000
```

or, if you have MagicDNS enabled:

```
http://ai-server:3000
```

### 6. Pull Your First Model

```bash
# Open a shell into the running Ollama container
docker exec -it ollama ollama pull llama3.2

# Verify the model is available
docker exec -it ollama ollama list
```

The model will immediately appear in the Open WebUI interface.

---

## Managing the Stack

```bash
# Stop all services
docker compose down

# Restart a single service after a config change
docker compose restart open-webui

# View resource usage
docker stats

# Remove everything including the model volume (WARNING: deletes downloaded models)
docker compose down -v
```

---

## Security Notes

- The `.env` file contains secrets — it is listed in `.gitignore` and must never be committed.
- Ollama's API port (11434) is bound to `127.0.0.1` inside the Docker network only; it is not directly accessible over Tailscale.
- Open WebUI (port 3000) is bound to `0.0.0.0` so Tailscale can route to it. If you also have an external network interface with a public IP, add a `ufw` rule to restrict port 3000 to the Tailscale subnet: `sudo ufw allow in on tailscale0 to any port 3000`.
- Enable Open WebUI's built-in user authentication for an additional layer of access control (configured via the `WEBUI_AUTH` environment variable).

---

## Repository Structure

```
homelab/
├── README.md          # This file — overview and setup guide
├── SETUP.md           # Tailscale install and secure-access walkthrough
├── docker-compose.yml # Ollama + Open WebUI service definitions
├── .env.example       # Template for environment variables
└── .gitignore         # Excludes .env and other sensitive files
```
