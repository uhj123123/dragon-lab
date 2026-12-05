# Chat/tool server (Mac node)

A thin HTTP process in front of a local [mlx_vlm](https://github.com/Blaizzy/mlx-vlm) (or any OpenAI-compatible) model server. The model is a separate program, bound to localhost. This process is only the door: health, streaming chat, and a compatibility endpoint for tools.

This is a skeleton of the pattern used on the Mac node. The private lab's UI, memory store, and image-tool hooks are not included.

## Why it is split this way

- The model server can stay up while the chat process is restarted.
- Bind addresses are not hardcoded. `LISTEN_HOSTS` can be localhost only, or a short list of private LAN / Tailscale interfaces. Do not bind a public interface.
- One lock around the model: a 16 GB-class or unified-memory box handles one generation at a time, so requests queue instead of trampling each other.
- Startup waits until `/v1/models` reports a name. A `/health` check that returns 200 before the weights are loaded is not good enough — the status payload includes `model_ready`.

## Run

In one shell, start the model server on localhost only:

```bash
python -m mlx_vlm.server --host localhost --port 18791 --model /path/to/model
```

In another:

```bash
export LISTEN_HOSTS=localhost
export PORT=8790
export MODEL_SERVER_URL=http://localhost:18791
python server.py
```

On the lab's Mac node the chat process is started by hand after a reboot. The model server is also started by hand. Neither is a login daemon.

## Endpoints

| Path | Role |
| --- | --- |
| `GET /health`, `GET /api/status` | Liveness, plus `model_ready` |
| `POST /api/chat` | Streaming chat, one JSON object per line |
| `POST /v1/chat/completions` | OpenAI-compatible, non-stream, for tools |
| `GET /v1/models` | The upstream model name |

Required: Python 3.10+, `aiohttp`.
