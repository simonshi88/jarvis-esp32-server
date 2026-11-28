"""Cloud ASR/TTS check on isolated loopback ports, with Agent HTTP forbidden.

Run from the gateway directory: .venv/bin/python -m extensions.jarvis.checks.check_echo
Uses configured cloud speech credentials; does not modify config or require AgentScope.
"""
import asyncio
import json
import os
import subprocess
import sys
from unittest.mock import patch

import opuslib_next
import websockets
from aiohttp import web
from config.settings import load_config
from core.websocket_server import WebSocketServer
from extensions.jarvis.browser_test import register_browser_test

async def run():
    config = await load_config()
    config["server"].update(ip="127.0.0.1", auth_key="echo-check-local-only", auth={"enabled":False})
    selected = config["selected_module"]["LLM"]
    assert config["LLM"][selected]["type"] == "jarvis"
    config["LLM"][selected].update(url="http://127.0.0.1:1/unavailable", token_env="JARVIS_ECHO_CHECK_MISSING_TOKEN")
    os.environ.pop("JARVIS_ECHO_CHECK_MISSING_TOKEN", None)
    config["browser_test"] = {"token":"echo-check-local-access"}
    # The only configured LLM is a protocol adapter; model HTTP is forbidden.
    with patch("extensions.jarvis.provider.httpx.Client", side_effect=AssertionError("Agent/LLM HTTP called")) as model_http:
        server = WebSocketServer(config)
        async with websockets.serve(server._handle_connection, "127.0.0.1", 0) as native:
            port = native.sockets[0].getsockname()[1]
            config["server"]["port"] = port
            app = web.Application()
            register_browser_test(app, config)
            runner = web.AppRunner(app)
            await runner.setup()
            site = web.TCPSite(runner, "127.0.0.1", 0)
            await site.start()
            http_port = site._server.sockets[0].getsockname()[1]
            try:
                pcm = []
                async with websockets.connect(f"ws://127.0.0.1:{port}/xiaozhi/v1/", additional_headers={"Device-Id":"echo-fixture", "Client-Id":"echo-check", "X-Jarvis-Test-Mode":"echo"}) as device:
                    await device.send(json.dumps({"type":"hello","version":1,"transport":"websocket","audio_params":{"format":"opus","sample_rate":16000,"channels":1,"frame_duration":60}}))
                    await device.recv()
                    await asyncio.sleep(1)
                    await device.send(json.dumps({"type":"listen","state":"detect","text":"这是一段语音回读测试。"}))
                    decoder=opuslib_next.Decoder(16000,1)
                    while True:
                        data=await asyncio.wait_for(device.recv(),60)
                        if isinstance(data,bytes): pcm.append(decoder.decode(data,1920))
                        elif json.loads(data).get("state")=="stop": break
                assert pcm, "fixture TTS missing"
                async with websockets.connect(f"ws://127.0.0.1:{http_port}/xiaozhi/test/ws",origin=f"http://127.0.0.1:{http_port}") as browser:
                    await browser.send(json.dumps({"type":"auth","token":config["browser_test"]["token"],"mode":"echo"}))
                    ready=json.loads(await browser.recv()); assert ready.get("mode")=="echo",ready
                    await browser.send(json.dumps({"type":"start"}))
                    for chunk in pcm:
                        await browser.send(chunk)
                        await asyncio.sleep(.06)
                    await browser.send(json.dumps({"type":"stop"}))
                    heard=answer=""; audio=0; mode=None
                    while True:
                        data=await asyncio.wait_for(browser.recv(),60)
                        if isinstance(data,bytes): audio+=len(data); continue
                        event=json.loads(data)
                        assert event["type"]!="error",event
                        if event["type"]=="stt": heard=event["text"]
                        if event["type"]=="answer_final": answer=event["text"]
                        if event["type"]=="agent": mode=event["agent_id"]
                        if event["type"]=="tts" and event["state"]=="stop": break
                    assert heard and heard==answer and audio>0 and mode=="asr_tts_echo", (heard,answer,audio,mode)
                    await browser.send(json.dumps({"type":"abort"}))
                    assert json.loads(await asyncio.wait_for(browser.recv(),15))["type"]=="aborted"
                    print("Echo ASR -> exact text -> TTS: PASS; PCM bytes:",audio,flush=True)
                model_http.assert_not_called()
                print("Agent/LLM calls: 0; missing gateway credential: supported; abort: PASS",flush=True)
            finally:
                await runner.cleanup()

if __name__ == "__main__":
    if "--worker" in sys.argv:
        asyncio.run(run())
    else:
        # Upstream audio workers can outlive a failed cloud handshake.
        # Bound the whole diagnostic process, including thread shutdown.
        try:
            result = subprocess.run([sys.executable, "-m", "extensions.jarvis.checks.check_echo", "--worker"], timeout=100)
            raise SystemExit(result.returncode)
        except subprocess.TimeoutExpired:
            raise SystemExit("Echo check timed out; inspect cloud ASR/TTS connectivity.")
