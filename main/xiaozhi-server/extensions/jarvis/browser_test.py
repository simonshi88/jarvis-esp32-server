"""Browser PCM adapter to the real Xiaozhi device WebSocket, in the same server."""
import asyncio
import hmac
import ipaddress
import json
import os
import time
import uuid
from pathlib import Path

import opuslib_next
import websockets
from aiohttp import web, WSMsgType
from core.auth import AuthManager
from .echo import validate_mode

STATIC = Path(__file__).with_name("speech_static")
ASSETS = {"index.html", "app.js", "style.css", "capture.js"}


class BrowserSession:
    def __init__(self, browser, config, mode="agent"):
        self.mode = validate_mode(mode)
        selected = config.get("selected_module", {}).get("LLM")
        if mode == "echo" and config.get("LLM", {}).get(selected, {}).get("type") != "jarvis":
            raise ValueError("Echo mode requires the Jarvis extension provider")
        self.browser = browser
        self.config = config
        self.device = None
        self.reader = None
        self.abort_ack = None
        self.state = "ready"
        self.started = time.monotonic()
        self.total = 0
        self.pending = bytearray()

    async def send(self, kind, **fields):
        await self.browser.send_json({"type": kind, **fields})

    async def connect(self):
        server = self.config["server"]
        host = server.get("ip", "127.0.0.1")
        if host in {"0.0.0.0", "::"}:
            host = "127.0.0.1"
        if ":" in host:
            host = "[" + host + "]"
        client = uuid.uuid4().hex
        device_id = "browser-" + client
        headers = {"Device-Id": device_id, "Client-Id": client, "X-Jarvis-Test-Mode": self.mode}
        if self.mode == "agent" and os.getenv("JARVIS_TEST_ADMIN_TOKEN"):
            headers["X-Jarvis-Test-Admin"] = os.environ["JARVIS_TEST_ADMIN_TOKEN"]
        if server.get("auth", {}).get("enabled"):
            token = AuthManager(server["auth_key"]).generate_token(client, device_id)
            headers["Authorization"] = "Bearer " + token
        self.device = await websockets.connect(
            f"ws://{host}:{server.get('port', 8000)}/xiaozhi/v1/",
            additional_headers=headers, open_timeout=10, max_size=1048576,
        )
        self.encoder = opuslib_next.Encoder(16000, 1, opuslib_next.APPLICATION_VOIP)
        self.decoder = opuslib_next.Decoder(16000, 1)
        await self.device.send(json.dumps({"type":"hello", "version":1,
            "transport":"websocket", "features":{"jarvis_display":True}, "audio_params":{"format":"opus",
            "sample_rate":16000,"channels":1,"frame_duration":60}}))
        hello = json.loads(await asyncio.wait_for(self.device.recv(), 10))
        if hello.get("type") != "hello":
            raise ValueError("device hello failed")
        self.reader = asyncio.create_task(self.read_device())
        self.state = "ready"
        self.started = time.monotonic()

    async def read_device(self):
        try:
            async for data in self.device:
                if isinstance(data, bytes):
                    if self.state == "playing":
                        await self.browser.send_bytes(self.decoder.decode(data, 1920))
                    continue
                message = json.loads(data)
                kind = message.get("type")
                if self.state == "cancelling":
                    if kind == "jarvis_abort_ack" and self.abort_ack and not self.abort_ack.done():
                        self.abort_ack.set_result(True)
                    continue
                if kind == "jarvis":
                    event = message.get("event", {})
                    event_type = event.get("type")
                    if event_type == "meta":
                        await self.send("agent", agent_id=event.get("agent_id"),
                                        test_mode=event.get("test_mode"), identity_bound=event.get("identity_bound"), test_admin=event.get("test_admin"))
                    elif event_type == "display.delta":
                        await self.send("answer", text=event.get("text", ""))
                    elif event_type == "display.final":
                        # Upstream STT removes punctuation for device display.
                        # Echo exposes the unmodified ASR text actually sent to TTS.
                        if self.mode == "echo":
                            await self.send("stt", text=event.get("text", ""), final=True)
                        await self.send("answer_final", text=event.get("text", ""))
                elif kind == "stt":
                    await self.send("stt", text=message.get("text", ""), final=True)
                elif kind == "tts":
                    state = message.get("state")
                    if state == "start":
                        self.state = "playing"
                        await self.send("tts", state="start")
                    elif state == "sentence_start" and message.get("text"):
                        await self.send("speech", text=message["text"])
                    elif state == "stop" and self.state not in {"recording", "cancelling"}:
                        self.state = "ready"
                        self.started = time.monotonic()
                        await self.send("tts", state="stop")
                elif kind == "alert":
                    await self.send("error", message=message.get("message", "网关处理失败"))
        except asyncio.CancelledError:
            raise
        except Exception:
            await self.send("error", message="网关连接中断，请重新连接。")
            await self.browser.close()
        else:
            await self.browser.close()

    async def close_device(self):
        if self.reader:
            self.reader.cancel()
            await asyncio.gather(self.reader, return_exceptions=True)
            self.reader = None
        if self.device:
            await self.device.close()
            self.device = None

    async def loop(self):
        try:
            await self.connect()
            await self.send("ready", mode=self.mode)
            while not self.browser.closed:
                limit = 30 if self.state == "recording" else 150 if self.state in {"processing", "playing"} else 120
                remaining = limit - (time.monotonic() - self.started)
                event = await asyncio.wait_for(self.browser.receive(), max(.01, remaining))
                if event.type in {WSMsgType.CLOSE, WSMsgType.CLOSED, WSMsgType.ERROR}:
                    break
                if event.type == WSMsgType.BINARY:
                    data = event.data
                    self.total += len(data)
                    if self.state != "recording" or not data or len(data) % 2 or len(data) > 8192 or self.total > 960000:
                        raise ValueError("invalid audio frame")
                    self.pending.extend(data)
                    while len(self.pending) >= 1920:
                        frame = bytes(self.pending[:1920])
                        del self.pending[:1920]
                        await self.device.send(self.encoder.encode(frame, 960))
                elif event.type == WSMsgType.TEXT:
                    message = json.loads(event.data)
                    if not isinstance(message, dict):
                        raise ValueError("invalid control")
                    kind = message.get("type")
                    if kind == "start" and self.state == "ready":
                        self.total = 0
                        self.pending.clear()
                        self.state = "recording"
                        self.started = time.monotonic()
                        await self.device.send(json.dumps({"type":"listen", "state":"start", "mode":"manual"}))
                        await self.send("listening")
                    elif kind == "stop" and self.state == "recording":
                        if not self.total:
                            raise ValueError("no audio received")
                        if self.pending:
                            frame = bytes(self.pending).ljust(1920, b"\x00")
                            await self.device.send(self.encoder.encode(frame, 960))
                            self.pending.clear()
                        self.state = "processing"
                        self.started = time.monotonic()
                        await self.device.send(json.dumps({"type":"listen", "state":"stop", "mode":"manual"}))
                        await self.send("processing")
                    elif kind == "abort":
                        self.state = "cancelling"
                        self.pending.clear()
                        self.total = 0
                        self.abort_ack = asyncio.get_running_loop().create_future()
                        await self.device.send(json.dumps({"type":"abort", "reset_input":True}))
                        await asyncio.wait_for(self.abort_ack, 15)
                        self.state = "ready"
                        self.started = time.monotonic()
                        await self.send("aborted")
                    else:
                        raise ValueError("invalid control state")
        except asyncio.CancelledError:
            raise
        except Exception:
            if not self.browser.closed:
                await self.send("error", message="连接或语音处理失败、超时，请重新连接后重试。")
        finally:
            await self.close_device()
            await self.browser.close()


def register_browser_test(app, config):
    token = config.get("browser_test", {}).get("token", "")
    if not isinstance(token, str) or len(token) < 16:
        return
    active = {}

    async def asset(request):
        name = request.match_info.get("name", "index.html")
        if name not in ASSETS:
            raise web.HTTPNotFound()
        return web.FileResponse(STATIC / name, headers={"Cache-Control":"no-store"})

    async def socket(request):
        # This page has a server-side admin identity; device OTA/WS remain available on LAN.
        if os.getenv("JARVIS_TEST_ADMIN_TOKEN"):
            try:
                local = ipaddress.ip_address(request.remote or "").is_loopback
            except ValueError:
                local = False
            if not local:
                raise web.HTTPForbidden(text="Admin test page is available via localhost only")
        origin = request.headers.get("Origin")
        if origin and origin != f"{request.scheme}://{request.host}":
            raise web.HTTPForbidden()
        if len(active) >= 2:
            raise web.HTTPServiceUnavailable()
        marker = object()
        ws = web.WebSocketResponse(max_msg_size=8192, heartbeat=30)
        active[marker] = ws
        try:
            await ws.prepare(request)
            event = await asyncio.wait_for(ws.receive(), 10)
            auth = json.loads(event.data) if event.type == WSMsgType.TEXT else {}
            supplied = auth.get("token") if isinstance(auth, dict) else None
            if not isinstance(supplied, str) or auth.get("type") != "auth" or not hmac.compare_digest(supplied.encode(), token.encode()):
                await ws.close(code=1008)
                return ws
            mode = validate_mode(auth.get("mode", "agent"))
            await BrowserSession(ws, config, mode=mode).loop()
        except (ValueError, asyncio.TimeoutError):
            await ws.close(code=1008)
        finally:
            active.pop(marker, None)
        return ws

    async def shutdown(app):
        await asyncio.gather(*(ws.close(code=1001) for ws in list(active.values())))

    async def redirect(request):
        raise web.HTTPFound("/xiaozhi/test/")

    app.on_shutdown.append(shutdown)
    app.router.add_get("/xiaozhi/test", redirect)
    app.router.add_get("/xiaozhi/test/ws", socket)
    app.router.add_get("/xiaozhi/test/", asset)
    app.router.add_get("/xiaozhi/test/{name}", asset)
