# -*- coding: utf-8 -*-
"""Talk to a local MLX model server over the OpenAI-compatible API.

The model server (mlx_vlm or similar) is a separate process, bound to
localhost. This process is a thin client: one shared lock, because the
local model handles one request at a time, plus a streaming reader for
the chat UI and a one-shot helper for background work.
"""
import asyncio
import json

from aiohttp import ClientTimeout

import config

model_lock = asyncio.Lock()
model_name = ""


def set_model_name(name):
    global model_name
    model_name = name


async def stream_model_reply(http_session, request_body):
    """Yield (kind, payload) as the upstream server streams.

    kind is "text", "reason", or "usage".
    """
    body = dict(request_body)
    body["stream"] = True
    body["stream_options"] = {"include_usage": True}
    if model_name:
        body["model"] = model_name

    url = config.MODEL_SERVER_URL + "/v1/chat/completions"
    timeout = ClientTimeout(total=None, sock_read=900)
    async with http_session.post(url, json=body, timeout=timeout) as response:
        if response.status != 200:
            error_text = (await response.text())[:300]
            raise RuntimeError("model server returned %d: %s" % (response.status, error_text))

        pending = b""
        async for chunk in response.content.iter_any():
            pending = pending + chunk
            while b"\n" in pending:
                line, pending = pending.split(b"\n", 1)
                line = line.strip()
                if not line.startswith(b"data:"):
                    continue
                payload = line[5:].strip()
                if payload == b"[DONE]":
                    return
                try:
                    data = json.loads(payload)
                except ValueError:
                    continue

                if data.get("usage"):
                    yield "usage", data["usage"]
                for choice in data.get("choices") or []:
                    delta = choice.get("delta") or {}
                    reasoning = delta.get("reasoning_content") or delta.get("reasoning")
                    if reasoning:
                        yield "reason", reasoning
                    if delta.get("content"):
                        yield "text", delta["content"]


async def ask_model_once(http_session, messages, max_tokens=1500, temperature=0.3):
    """Wait for a full answer. Used for summaries and other background work."""
    request_body = {"messages": messages, "max_tokens": max_tokens}
    request_body.update(config.SAMPLING_SETTINGS)
    request_body["temperature"] = temperature
    answer = ""
    async with model_lock:
        async for kind, content in stream_model_reply(http_session, request_body):
            if kind == "text":
                answer = answer + content
    return answer.strip()
