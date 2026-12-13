import json
import os
from pathlib import Path
import subprocess
import unittest


ROOT = Path(__file__).resolve().parents[1]
TAILSCALE_IP = "100.64.0.10"
SECRET = "test-secret-not-real"


def compose_config(**values):
    env = {
        key: value for key, value in os.environ.items()
        if not key.upper().startswith("COMPOSE_")
        and key.upper() not in {"TAILSCALE_IP", "WEBUI_SECRET_KEY", "DEFAULT_USER_ROLE"}
    }
    env.update(COMPOSE_DISABLE_ENV_FILE="1", **values)
    return subprocess.run(
        ["docker", "compose", "-f", "docker-compose.yml", "config", "--format", "json"],
        cwd=ROOT, env=env, capture_output=True, text=True, check=False,
    )


class ComposeTests(unittest.TestCase):
    def services(self):
        result = compose_config(TAILSCALE_IP=TAILSCALE_IP, WEBUI_SECRET_KEY=SECRET)
        self.assertEqual(result.returncode, 0, result.stderr)
        return json.loads(result.stdout)["services"]

    def test_ollama_readiness(self):
        self.assertEqual(self.services()["ollama"]["healthcheck"]["test"], ["CMD", "ollama", "list"])

    def test_webui_binds_only_to_tailscale_ip(self):
        ports = self.services()["open-webui"]["ports"]
        self.assertEqual(
            [(p.get("host_ip"), str(p["published"]), p["target"]) for p in ports],
            [(TAILSCALE_IP, "3000", 8080)],
        )

    def test_tailnet_ip_is_required(self):
        result = compose_config(WEBUI_SECRET_KEY=SECRET)
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("tailscale ip -4", result.stderr)

    def test_webui_secret_is_required(self):
        result = compose_config(TAILSCALE_IP=TAILSCALE_IP)
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("openssl rand -hex 32", result.stderr)

    def test_new_accounts_default_to_pending(self):
        env = self.services()["open-webui"]["environment"]
        self.assertEqual(env["DEFAULT_USER_ROLE"], "pending")
        self.assertEqual(env["WEBUI_SECRET_KEY"], SECRET)

    def test_sample_leaves_required_values_empty(self):
        values = dict(
            line.split("=", 1) for line in (ROOT / ".env.example").read_text(encoding="utf-8").splitlines()
            if line and not line.startswith("#")
        )
        self.assertEqual(values.get("TAILSCALE_IP"), "")
        self.assertEqual(values["WEBUI_SECRET_KEY"], "")
        self.assertEqual(values["DEFAULT_USER_ROLE"], "pending")
