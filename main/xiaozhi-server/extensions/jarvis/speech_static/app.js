const $ = (id) => document.getElementById(id);
const ui = Object.fromEntries(["token","connect","talk","abort","status","dot","timer","transcript","error","result-label","microphone","refresh-mics","mic-hint","answer","speech","agent-mode","test-mode","answer-title"].map(id => [id,$(id)]));
let ws, context, stream, capture, source, mute;
let interruptResolve, interruptReject;
let state = "offline", held = false, captureEpoch = 0, recording = false;
let timer, started = 0, flushResolve, playbackAt = 0, ttsFinished = false;
let sources = new Set();

let refreshingMicrophones = false;
function microphoneError(error) {
  switch (error.name) {
    case "NotAllowedError":
    case "SecurityError":
      return "麦克风权限被拒绝。请允许此页面使用麦克风；若应用内浏览器无法授权，请用 Windows Chrome / Edge 打开同一地址。";
    case "NotFoundError":
      return "没有找到麦克风。请检查 Windows 输入设备、USB / 蓝牙连接，再点击“授权并刷新设备”。";
    case "NotReadableError":
      return "麦克风无法打开，可能被其他程序独占或被系统隐私设置禁用。请检查 Windows 的麦克风访问权限。";
    case "OverconstrainedError":
      return "所选麦克风已不可用。请刷新设备列表并重新选择，也可选择“系统默认麦克风”。";
    default:
      return error.message || "无法读取麦克风设备，请用 Chrome / Edge 重试。";
  }
}
async function refreshMicrophones(requestPermission = false) {
  if (refreshingMicrophones) return;
  if (!navigator.mediaDevices?.enumerateDevices) {
    ui["mic-hint"].textContent = "当前浏览器未提供音频设备访问，请用 Chrome / Edge 通过 localhost 或 HTTPS 打开此页面。";
    return;
  }
  refreshingMicrophones = true; controls();
  let permissionStream;
  try {
    if (requestPermission) {
      ui.error.hidden = true;
      ui["mic-hint"].textContent = "请在浏览器提示中允许麦克风访问…";
      permissionStream = await navigator.mediaDevices.getUserMedia({audio:true,video:false});
    }
    let deviceTimer;
    let devices;
    try {
      devices = (await Promise.race([
        navigator.mediaDevices.enumerateDevices(),
        new Promise((_, reject) => { deviceTimer = setTimeout(() => reject(new Error("读取设备超时，请使用 Chrome / Edge 或点击授权后重试。")), 5000); })
      ])).filter(device => device.kind === "audioinput");
    } finally { clearTimeout(deviceTimer); }
    const selected = ui.microphone.value;
    ui.microphone.replaceChildren(new Option("系统默认麦克风", ""));
    devices.forEach((device, index) => {
      if (device.deviceId) {
        ui.microphone.add(new Option(device.label || `麦克风 ${index + 1}（授权后显示名称）`, device.deviceId));
      }
    });
    if (selected && !devices.some(device => device.deviceId === selected)) {
      const unavailable = new Option("原选设备已断开，请重新选择", selected);
      unavailable.disabled = true;
      ui.microphone.add(unavailable);
    }
    ui.microphone.value = selected;
    if (selected && !devices.some(device => device.deviceId === selected)) {
      ui["mic-hint"].textContent = "原选麦克风已不可用，请选择另一个输入设备。";
    } else if (!devices.length) {
      ui["mic-hint"].textContent = "尚未检测到输入设备。请点击“授权并刷新设备”；应用内浏览器若仍为空，请改用 Chrome / Edge。";
    } else if (devices.some(device => !device.label)) {
      ui["mic-hint"].textContent = "浏览器尚未公开设备名称，请点击“授权并刷新设备”并允许麦克风权限。";
    } else {
      ui["mic-hint"].textContent = "已更新输入设备。请选择要使用的麦克风；授权检查不上传音频。";
    }
  } catch (error) {
    const message = microphoneError(error);
    ui["mic-hint"].textContent = message;
    if (requestPermission) showError(message);
  } finally {
    permissionStream?.getTracks().forEach(track => track.stop());
    refreshingMicrophones = false; controls();
  }
}

function status(text) { ui.status.textContent = text; }
function controls() {
  const busy = ["starting","recording","processing","playing"].includes(state);
  ui.microphone.disabled = refreshingMicrophones || busy;
  ui["refresh-mics"].disabled = refreshingMicrophones || busy;
  ui.talk.disabled = refreshingMicrophones || !["ready","recording","starting","processing","playing"].includes(state);
  ui.abort.disabled = !["starting","recording","processing","playing"].includes(state);
  ui["test-mode"].disabled = !!ws;
  ui.connect.textContent = ws ? "断开连接" : "连接测试";
  ui.dot.classList.toggle("active", !!ws && state !== "connecting");
  ui.talk.classList.toggle("recording", recording);
}
function showError(message) { ui.error.textContent = message; ui.error.hidden = false; }
function clearPlayback() {
  for (const node of sources) { node.onended = null; try { node.stop(); } catch {} }
  sources.clear(); playbackAt = 0; ttsFinished = false;
}
function releaseMic() {
  captureEpoch++; recording = false; held = false; clearInterval(timer);
  stream?.getTracks().forEach(track => track.stop());
  source?.disconnect(); capture?.disconnect(); mute?.disconnect();
  stream = capture = source = mute = null;
  if (flushResolve) { flushResolve(); flushResolve = null; }
}
function send(data) { if (ws?.readyState === WebSocket.OPEN) ws.send(JSON.stringify(data)); }
function reset(text = "尚未连接") {
  releaseMic(); clearPlayback(); state = "offline"; status(text); controls();
}
function fail(message) {
  showError(message); releaseMic(); clearPlayback();
  send({type:"abort"});
  state = ws?.readyState === WebSocket.OPEN ? "ready" : "offline";
  status("测试未完成"); controls();
}
function playbackDone() {
  if (ttsFinished && sources.size === 0) {
    ttsFinished = false; state = "ready"; status("回答结束，可以继续说话"); controls();
  }
}
function play(buffer) {
  const view = new DataView(buffer);
  if (view.byteLength % 2) throw new Error("返回音频不是完整 PCM16 数据");
  const audio = context.createBuffer(1, view.byteLength / 2, 16000);
  const samples = audio.getChannelData(0);
  for (let i = 0; i < samples.length; i++) samples[i] = view.getInt16(i * 2, true) / 32768;
  const node = context.createBufferSource();
  node.buffer = audio; node.connect(context.destination); sources.add(node);
  node.onended = () => { sources.delete(node); node.disconnect(); playbackDone(); };
  playbackAt = Math.max(playbackAt, context.currentTime + 0.06);
  node.start(playbackAt); playbackAt += audio.duration;
}
ui.connect.onclick = async () => {
  if (ws) {
    const old = ws; ws = null; old.close(); reset("已断开"); return;
  }
  if (!window.isSecureContext || !navigator.mediaDevices?.getUserMedia) {
    showError("麦克风需要安全页面。请用 localhost 或 HTTPS；应用内浏览器无法访问时请改用 Chrome / Edge。"); return;
  }
  if (!ui.token.value.trim()) { showError("请先填写测试访问口令。"); return; }
  ui.error.hidden = true;
  try {
    context ||= new AudioContext({sampleRate:16000});
    await context.resume();
    if (context.sampleRate !== 16000) throw new Error("浏览器不支持 16 kHz AudioContext，请使用新版 Chrome / Edge。");
    const url = new URL("./ws", location.href);
    url.protocol = location.protocol === "https:" ? "wss:" : "ws:";
    const socket = new WebSocket(url);
    ws = socket; socket.binaryType = "arraybuffer";
    state = "connecting"; status("正在连接测试服务…"); controls();
    socket.onopen = () => {
      socket.send(JSON.stringify({type:"auth",token:ui.token.value.trim(),mode:ui["test-mode"].value}));
    };
    socket.onmessage = ({data}) => {
      if (ws !== socket) return;
      try {
        if (data instanceof ArrayBuffer) {
          if (state === "playing") play(data);
          return;
        }
        const message = JSON.parse(data);
        if (state === "cancelling" && !["aborted", "error"].includes(message.type)) return;
        switch (message.type) {
          case "ready":
            state = "ready";
            ui["agent-mode"].textContent = message.mode === "echo" ? "仅 ASR → TTS · 不调用 LLM" : "等待 Agent 信息";
            ui["answer-title"].textContent = message.mode === "echo" ? "回读文字（识别原文）" : "AI 回答";
            ui.answer.textContent = "…"; ui.speech.textContent = "…";
            status("已连接，按住按钮开始录音"); break;
          case "listening": status("正在录音，松开后回答"); break;
          case "processing": state = "processing"; status("正在完成识别…"); break;
          case "stt":
            ui.transcript.textContent = message.text || "…";
            ui["result-label"].textContent = message.final ? "识别完成" : "实时识别中";
            break;
          case "agent":
            ui["agent-mode"].textContent = message.agent_id === "asr_tts_echo" ? "仅 ASR → TTS · 不调用 LLM" : message.test_mode ? "测试 Agent · voice_test" : "真实工作流 · home_jarvis" + (message.test_admin ? " · 测试管理员" : message.identity_bound ? "" : " · 无业务权限访客");
            break;
          case "answer_final": ui.answer.textContent = message.text || ""; break;
          case "speech":
            if (ui.speech.textContent === "…") ui.speech.textContent = "";
            ui.speech.textContent += message.text || "";
            break;
          case "answer":
            if (ui.answer.textContent === "…") ui.answer.textContent = "";
            ui.answer.textContent += message.text || "";
            break;
          case "tts":
            if (message.state === "start") {
              releaseMic(); clearPlayback(); state = "playing"; status(ui["test-mode"].value === "echo" ? "正在回读识别结果…" : "Jarvis 正在回答…");
            } else { ttsFinished = true; playbackDone(); }
            break;
          case "aborted":
            clearPlayback(); state = "ready"; status("已打断，可以继续说话"); interruptResolve?.(); break;
          case "error": fail(message.message); break;
        }
        controls();
      } catch (error) { fail(error.message); }
    };
    socket.onerror = () => { if (ws === socket) showError("连接失败，请检查后端是否启动及语音测试配置。"); };
    socket.onclose = ({code}) => {
      if (ws !== socket) return;
      interruptReject?.(); ws = null; reset("连接已关闭");
      if (code === 1008) showError("口令错误、请求格式错误或连接超时，请检查后重连。");
      if (code === 1013) showError("已有两个测试连接，请关闭其他测试页面后重试。");
    };
  } catch (error) { fail(error.message); }
};
async function interrupt() {
  releaseMic(); clearPlayback(); state = "cancelling"; status("正在打断…"); controls();
  await new Promise((resolve, reject) => {
    const timeout = setTimeout(() => { interruptResolve = interruptReject = null; reject(new Error("打断超时，请重新连接")); }, 16000);
    interruptResolve = () => { clearTimeout(timeout); interruptResolve = interruptReject = null; resolve(); };
    interruptReject = () => { clearTimeout(timeout); interruptResolve = interruptReject = null; reject(new Error("连接已关闭")); };
    send({type:"abort"});
  });
}
async function startRecording() {
  if (refreshingMicrophones) return;
  if (["processing", "playing"].includes(state)) {
    const pending = interrupt(); held = true;
    try { await pending; } catch (error) { fail(error.message); return; }
    if (!held) return;
  }
  if (state !== "ready") return;
  held = true; const epoch = ++captureEpoch;
  state = "starting"; ui.error.hidden = true; ui.answer.textContent = "…"; ui.speech.textContent = "…"; ui.transcript.textContent = "…"; status("正在打开麦克风…"); controls();
  try {
    await context.resume();
    const selectedDevice = ui.microphone.value;
    const mic = await navigator.mediaDevices.getUserMedia({
      audio:{
        ...(selectedDevice ? {deviceId:{exact:selectedDevice}} : {}),
        channelCount:1,echoCancellation:true,noiseSuppression:true
      },video:false
    });
    if (epoch !== captureEpoch || !ws) { mic.getTracks().forEach(track => track.stop()); return; }
    stream = mic;
    const track = mic.getAudioTracks()[0];
    if (!track) throw new Error("所选设备没有提供音频轨道，请重新选择麦克风。");
    track.onended = () => {
      if (epoch === captureEpoch) fail("麦克风已断开或访问权限被撤销，请刷新设备并重新选择。");
    };
    ui["mic-hint"].textContent = "本次输入：" + (track.label || "系统默认麦克风");
    await context.audioWorklet.addModule(new URL("./capture.js",location.href));
    if (epoch !== captureEpoch || !ws) { mic.getTracks().forEach(track => track.stop()); return; }
    capture = new AudioWorkletNode(context,"pcm-capture");
    capture.port.onmessage = ({data}) => {
      if (data.type === "flushed") { flushResolve?.(); flushResolve = null; return; }
      if (data.type === "pcm" && recording && ws?.readyState === WebSocket.OPEN) {
        if (ws.bufferedAmount > 256000) { fail("网络发送积压，请检查连接后重试。"); return; }
        ws.send(data.buffer);
      }
    };
    source = context.createMediaStreamSource(stream);
    mute = context.createGain(); mute.gain.value = 0;
    send({type:"start"}); recording = true; state = "recording";
    source.connect(capture); capture.connect(mute); mute.connect(context.destination);
    started = performance.now();
    ui.timer.textContent = "00:00 / 00:30";
    timer = setInterval(() => {
      const seconds = Math.floor((performance.now()-started)/1000);
      ui.timer.textContent = "00:"+String(Math.min(seconds,30)).padStart(2,"0")+" / 00:30";
      if (seconds >= 29) stopRecording();
    },100);
    controls();
    if (!held) await stopRecording();
  } catch(error) {
    if (epoch === captureEpoch) fail(microphoneError(error));
  }
}
async function stopRecording() {
  held = false;
  if (state !== "recording") return;
  state = "processing"; clearInterval(timer); source?.disconnect(); controls();
  const epoch = captureEpoch;
  await new Promise(resolve => {
    const timeout = setTimeout(resolve,1000);
    flushResolve = () => { clearTimeout(timeout); resolve(); };
    capture?.port.postMessage({type:"flush"});
  });
  if (epoch !== captureEpoch) return;
  releaseMic(); send({type:"stop"}); status("正在完成识别…"); controls();
}
ui.talk.onpointerdown = (event) => {
  if (event.button !== 0) return;
  event.preventDefault(); ui.talk.setPointerCapture(event.pointerId); startRecording();
};
ui.talk.onpointerup = ui.talk.onpointercancel = () => stopRecording();
ui.talk.onkeydown = event => {
  if ((event.code === "Space" || event.code === "Enter") && !event.repeat) {
    event.preventDefault(); startRecording();
  }
};
ui.talk.onkeyup = event => {
  if (event.code === "Space" || event.code === "Enter") { event.preventDefault(); stopRecording(); }
};
ui.abort.onclick = async () => {
  try { await interrupt(); } catch (error) { fail(error.message); }
};
window.addEventListener("blur", () => { if (recording || state === "starting") stopRecording(); });
window.addEventListener("pagehide", () => { releaseMic(); clearPlayback(); ws?.close(); });
controls();

ui["refresh-mics"].onclick = () => refreshMicrophones(true);
ui.microphone.onchange = () => {
  ui["mic-hint"].textContent = "已选择：" + ui.microphone.selectedOptions[0].textContent;
};
navigator.mediaDevices?.addEventListener?.("devicechange", () => refreshMicrophones());
refreshMicrophones();
