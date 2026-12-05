# -*- coding: utf-8 -*-
"""Thin HTTP front for a local MLX model server.

The model stays in its own process. This process is just the door:
health, a streaming chat endpoint, and an OpenAI-compatible
/v1/chat/completions for tools. Bind addresses come from the
environment (see config.py). Do not listen on every interface of a public network.

Usage:
    LISTEN_HOSTS=localhost PORT=8790 python server.py
"""
import asyncio
import json
import time
import uuid

from aiohttp import ClientSession, ClientTimeout, web

import config
import model_client


def json_line(kind, text, **extra):
    payload = {"kind": kind, "text": text}
    payload.update(extra)
    return json.dumps(payload, ensure_ascii=False) + "\n"


async def handle_status(request):
    """Cheap liveness + whether the model server has been seen."""
    ready = bool(model_client.model_name)
    return web.json_response({
        "ok": True,
        "model": model_client.model_name,
        "model_ready": ready,
        "context_limit": config.CONTEXT_LIMIT,
    }, status=200 if ready else 503)


async def handle_chat(request):
    """Streaming chat. Each line is a small JSON object (kind/text)."""
    body = await request.json()
    messages = body.get("messages") or []
    response = web.StreamResponse(
        status=200, headers={"Content-Type": "application/x-ndjson; charset=utf-8"}
    )
    await response.prepare(request)
    session = request.app["http_session"]
    req = {"messages": messages, "max_tokens": body.get("max_tokens", 2048)}
    req.update(config.SAMPLING_SETTINGS)
    try:
        async with model_client.model_lock:
            async for kind, content in model_client.stream_model_reply(session, req):
                if kind == "usage":
                    await response.write(json_line("usage", "", usage=content).encode("utf-8"))
                else:
                    await response.write(json_line(kind, content).encode("utf-8"))
        await response.write(json_line("done", "").encode("utf-8"))
    except Exception as error:
        await response.write(json_line("error", str(error)).encode("utf-8"))
    await response.write_eof()
    return response


async def handle_openai_chat(request):
    """OpenAI-compatible non-stream completion, for tools that expect that shape."""
    body = await request.json()
    messages = body.get("messages") or []
    req = {"messages": messages, "max_tokens": body.get("max_tokens", 2048)}
    req.update(config.SAMPLING_SETTINGS)
    if "temperature" in body:
        req["temperature"] = body["temperature"]
    answer, usage, reasoning = "", {}, ""
    session = request.app["http_session"]
    async with model_client.model_lock:
        async for kind, content in model_client.stream_model_reply(session, req):
            if kind == "text":
                answer += content
            elif kind == "reason":
                reasoning += content
            elif kind == "usage":
                usage = content
    message = {"role": "assistant", "content": answer}
    if reasoning:
        message["reasoning_content"] = reasoning
    return web.json_response({
        "id": "chatcmpl-" + uuid.uuid4().hex[:12],
        "object": "chat.completion",
        "created": int(time.time()),
        "model": model_client.model_name,
        "choices": [{"index": 0, "message": message, "finish_reason": "stop"}],
        "usage": usage,
    })


async def handle_models(request):
    return web.json_response({
        "object": "list",
        "data": [{"id": model_client.model_name or "local", "object": "model"}],
    })


async def on_startup(app):
    """Wait for the model server to report a name (up to two minutes)."""
    app["http_session"] = ClientSession()
    for _ in range(120):
        try:
            async with app["http_session"].get(
                config.MODEL_SERVER_URL + "/v1/models",
                timeout=ClientTimeout(total=3),
            ) as reply:
                data = await reply.json()
                model_client.set_model_name(data["data"][0]["id"])
                break
        except Exception:
            await asyncio.sleep(1)
    print("upstream model:", model_client.model_name or "(not ready)", flush=True)


async def on_cleanup(app):
    await app["http_session"].close()


def make_web_app():
    app = web.Application()
    app.on_startup.append(on_startup)
    app.on_cleanup.append(on_cleanup)
    app.add_routes([
        web.get("/health", handle_status),
        web.get("/api/status", handle_status),
        web.post("/api/chat", handle_chat),
        web.post("/v1/chat/completions", handle_openai_chat),
        web.get("/v1/models", handle_models),
    ])
    return app


async def main():
    runner = web.AppRunner(make_web_app())
    await runner.setup()
    for host in config.LISTEN_HOSTS:
        await web.TCPSite(runner, host, config.PORT).start()
    print("chat server listening:", config.LISTEN_HOSTS, config.PORT, flush=True)
    await asyncio.Event().wait()


if __name__ == "__main__":
    asyncio.run(main())
