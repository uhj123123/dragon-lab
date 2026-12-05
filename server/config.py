# -*- coding: utf-8 -*-
"""Settings for the thin chat/tool server.

Every bind address and upstream URL comes from the environment so the
same code can listen on localhost only, or on private LAN / Tailscale
interfaces, without baking those addresses into the repo.
"""
import os

# Comma-separated bind addresses. Default is localhost only.
# Example for a private lab: LISTEN_HOSTS=localhost,<lan-address>,<tailscale-address>
LISTEN_HOSTS = [h.strip() for h in os.environ.get("LISTEN_HOSTS", "localhost").split(",") if h.strip()]
PORT = int(os.environ.get("PORT", "8790"))

# Local MLX (or any OpenAI-compatible) model server. Keep this on localhost.
MODEL_SERVER_URL = os.environ.get("MODEL_SERVER_URL", "http://localhost:18791").rstrip("/")

CONTEXT_LIMIT = int(os.environ.get("CONTEXT_LIMIT", "131072"))

SAMPLING_SETTINGS = {
    "temperature": 0.65,
    "top_p": 0.8,
    "top_k": 20,
    "presence_penalty": 1.0,
}
