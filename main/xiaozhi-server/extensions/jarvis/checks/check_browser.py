"""Exercise the migrated browser WebSocket with simulated PCM microphone input."""
import asyncio
import json
import os
from pathlib import Path
import httpx
import opuslib_next
import websockets
import yaml

async def main():
    config = yaml.safe_load((Path(__file__).resolve().parents[3] / "data/.config.yaml").read_text())
    async with httpx.AsyncClient(trust_env=False) as client:
        for name in ["", "app.js", "capture.js", "style.css"]:
            response = await client.get("http://localhost:18003/xiaozhi/test/" + name)
            response.raise_for_status()
        print("Page and assets: OK")
    # Use the real gateway's TTS as a reproducible voice fixture; no audio file is saved.
    async with websockets.connect("ws://localhost:18000/xiaozhi/v1/", additional_headers={"Device-Id":"browser-fixture", "Client-Id":"check"}) as device:
        await device.send(json.dumps({"type":"hello", "version":1, "transport":"websocket", "audio_params":{"format":"opus", "sample_rate":16000,"channels":1,"frame_duration":60}}))
        await device.recv()
        await asyncio.sleep(1)
        await device.send(json.dumps({"type":"listen","state":"detect","text":"只回答：你好，请介绍一下你自己。"}))
        decoder = opuslib_next.Decoder(16000,1)
        pcm = []
        while True:
            data = await asyncio.wait_for(device.recv(),60)
            if isinstance(data,bytes):
                pcm.append(decoder.decode(data,960))
            elif json.loads(data).get("state") == "stop":
                break
    assert pcm
    async with websockets.connect("ws://localhost:18003/xiaozhi/test/ws",origin="http://localhost:18003") as ws:
        await ws.send(json.dumps({"type":"auth","token":config["browser_test"]["token"]}))
        assert json.loads(await ws.recv())["type"] == "ready"
        # Cancel during active microphone input, then reuse the same connection.
        await ws.send(json.dumps({"type":"start"}))
        await ws.send(bytes(1920))
        await ws.send(json.dumps({"type":"abort"}))
        while True:
            event = json.loads(await asyncio.wait_for(ws.recv(), 20))
            assert event["type"] != "error", event
            if event["type"] == "aborted": break
        print("Cancel during recording: OK")
        await ws.send(json.dumps({"type":"start"}))
        for chunk in pcm:
            await ws.send(chunk)
            await asyncio.sleep(.06)
        await ws.send(json.dumps({"type":"stop"}))
        heard = []
        answer = []
        audio = 0
        agent_id = None
        spoken = []
        while True:
            data = await asyncio.wait_for(ws.recv(),60)
            if isinstance(data,bytes):
                assert len(data) % 2 == 0
                audio += len(data)
                continue
            event = json.loads(data)
            assert event["type"] != "error", event
            if event["type"] == "agent": agent_id = event["agent_id"]
            if event["type"] == "speech": spoken.append(event["text"])
            if event["type"] == "stt": heard.append(event["text"])
            if event["type"] == "answer": answer.append(event["text"])
            if event["type"] == "tts" and event["state"] == "stop": break
        assert heard and answer and audio and spoken and agent_id
        if os.getenv("EXPECTED_AGENT"): assert agent_id == os.environ["EXPECTED_AGENT"]
        print("Active Agent:", agent_id)
        print("Spoken:", "".join(spoken))
        print("Recognized:", "".join(heard))
        print("Agent:", "".join(answer))
        print("Playback PCM bytes:", audio)
        await ws.send(json.dumps({"type":"abort"}))
        assert json.loads(await asyncio.wait_for(ws.recv(),15))["type"] == "aborted"
        print("Cancel without reconnect: OK")

if __name__ == "__main__":
    asyncio.run(main())
