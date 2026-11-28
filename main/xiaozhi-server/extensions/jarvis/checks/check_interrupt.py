"""Live native-protocol playback interruption check; no business writes."""
import asyncio,json
import websockets

async def main():
    async with websockets.connect("ws://127.0.0.1:18000/xiaozhi/v1/",additional_headers={"Device-Id":"interrupt-check","Client-Id":"interrupt-check"}) as ws:
        await ws.send(json.dumps({"type":"hello","version":1,"transport":"websocket","audio_params":{"format":"opus","sample_rate":16000,"channels":1,"frame_duration":60}}))
        hello=json.loads(await ws.recv())
        await ws.send(json.dumps({"type":"listen","state":"detect","text":"只回答：这是播放打断测试，现在正在播放一段稍长的语音，请等待后续测试完成。"}))
        while not isinstance(await asyncio.wait_for(ws.recv(),90),bytes): pass
        await ws.send(json.dumps({"type":"abort","reset_input":True}))
        while True:
            msg=await asyncio.wait_for(ws.recv(),20)
            if isinstance(msg,str) and json.loads(msg).get("type")=="jarvis_abort_ack": break
        try:
            msg=await asyncio.wait_for(ws.recv(),1)
            assert not isinstance(msg,bytes), "old audio arrived after abort acknowledgement"
        except asyncio.TimeoutError: pass
        print("Playback interrupted; stale audio absent after acknowledgement",flush=True)
        await ws.send(json.dumps({"type":"listen","state":"detect","text":"只回答后续正常"}))
        frames=0
        while True:
            msg=await asyncio.wait_for(ws.recv(),90)
            if isinstance(msg,bytes): frames+=1
            elif json.loads(msg).get("type")=="tts" and json.loads(msg).get("state")=="stop": break
        assert frames>0
        print("Same connection next turn audio packets:",frames,flush=True)

if __name__=="__main__": asyncio.run(main())
