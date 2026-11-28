"""Exercise OTA, device hello, AgentScope reply and cloud TTS without hardware."""
import asyncio
import json
import httpx
import websockets
import opuslib_next

async def main():
    async with httpx.AsyncClient(trust_env=False) as http:
        response = await http.post("http://127.0.0.1:18003/xiaozhi/ota/",
            headers={"Device-Id":"02:00:00:12:34:56", "Client-Id":"jarvis-check"},
            json={"application":{"version":"2.0.1"}, "board":{"type":"bread-compact-wifi"}})
        response.raise_for_status()
        ota = response.json()
        print("OTA OK")
    headers = {"Device-Id":"02:00:00:12:34:56", "Client-Id":"jarvis-check"}
    token = ota.get("websocket", {}).get("token")
    if token:
        headers["Authorization"] = "Bearer " + token
    async with websockets.connect(ota["websocket"]["url"], additional_headers=headers) as ws:
        await ws.send(json.dumps({"type":"hello", "version":1, "transport":"websocket",
            "audio_params":{"format":"opus", "sample_rate":16000,"channels":1,"frame_duration":60}}))
        hello = json.loads(await asyncio.wait_for(ws.recv(),10))
        assert hello["type"] == "hello", hello
        print("Device hello OK")
        await asyncio.sleep(2)
        await ws.send(json.dumps({"type":"listen", "state":"detect", "text":"请只回答：你好，连接成功。"}))
        packets = []
        frames = 0
        text = []
        while True:
            message = await asyncio.wait_for(ws.recv(), 90)
            if isinstance(message, bytes):
                packets.append(message)
                frames += 1
                continue
            event = json.loads(message)
            if event.get("type") == "tts":
                if event.get("text"):
                    text.append(event["text"])
                if event.get("state") == "stop":
                    break
        assert text, "No reply text"
        assert frames, "No TTS Opus packets"
        print("Reply:", "".join(text))
        print("TTS Opus packets:", frames)
        decoder = opuslib_next.Decoder(16000, 1)
        encoder = opuslib_next.Encoder(16000, 1, opuslib_next.APPLICATION_VOIP)
        await ws.send(json.dumps({"type":"listen", "state":"start", "mode":"manual"}))
        # Firmware normally keeps sending silent frames during the post-wakeup guard.
        for _ in range(40):
            await ws.send(encoder.encode(bytes(1920), 960))
            await asyncio.sleep(0.06)
        for packet in packets:
            pcm = decoder.decode(packet, 960)
            await ws.send(encoder.encode(pcm, 960))
            await asyncio.sleep(0.06)
        await ws.send(json.dumps({"type":"listen", "state":"stop", "mode":"manual"}))
        recognized = []
        audio_frames = 0
        while True:
            message = await asyncio.wait_for(ws.recv(), 90)
            if isinstance(message, bytes):
                audio_frames += 1
                continue
            event = json.loads(message)
            if event.get("type") == "stt":
                recognized.append(event.get("text", ""))
            if event.get("type") == "tts" and event.get("state") == "stop":
                break
        assert recognized, "No ASR transcript"
        assert audio_frames, "No audio reply after ASR"
        print("ASR:", "".join(recognized))
        print("Audio-input reply packets:", audio_frames)

if __name__ == "__main__":
    asyncio.run(main())
