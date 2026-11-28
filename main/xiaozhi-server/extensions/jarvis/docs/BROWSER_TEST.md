# 电脑麦克风测试（WSL）

在这个目录执行 `.venv/bin/python run_jarvis.py`，然后用 Windows Chrome / Edge
打开 http://localhost:18003/xiaozhi/test/ 。不需要另起前端服务或运行 AgentScope
旧的 run_speech_test.py。AgentScope 原有后端仍需在 18080 运行，以提供 AI 回答。

1. 输入原来的测试口令（现保存在本项目 data/.config.yaml 的 browser_test.token）。
2. 点击“授权并刷新设备”，选择麦克风，再连接测试。
3. 按住说话，松开后会分别显示识别文本、AgentScope 回答，并自动播放回答。
4. 正常连续说话保留上下文；取消会断开旧设备会话，重新连接并清空上下文。

不要把百炼 API Key 或 JARVIS_GATEWAY_TOKEN 填入页面。设备认证在网关内部处理。

页面和 /xiaozhi/test/ws 由网关原有 HTTP 服务提供。浏览器上传 PCM，网关转换成
Opus 后通过真实设备 WebSocket 进入 Paraformer → AgentScope → CosyVoice 链路，
再转回 PCM 播放。不另建 ASR/TTS 实现，不增加进程。

运行 `.venv/bin/python -m extensions.jarvis.checks.check_browser` 可用模拟音频验证页面资源、识别、
回答、播放音频和取消重连。真实麦克风权限和收音效果请在上述页面测试。
当前仅绑定本机；外部设备访问及 HTTPS 需要另行配置。


## 两个 Agent 与两套文字（AgentScope 2.0.8）

在 `/mnt/d/code/Jarvis/agentscope/.env` 设置 `JARVIS_VOICE_TEST_MODE=true`
使用独立测试 Agent，改为 `false` 使用现有 Home Jarvis 工作流；重启 AgentScope 生效。
测试口令不授予业务权限，真实模式目前以无业务权限访客运行。
页面第一轮回答显示实际 Agent；“AI 回答”显示完整文本，“语音播报”显示实际朗读内容。
长回答抽取少量原句播报，失败或表格内容只提示查看页面，不会退回朗读全文。
完整设计及限制见 `agentscope/docs/voice-agents-architecture.md`。

当前本地测试页已启用测试管理员身份（页面显示“测试管理员”）。普通设备无管理员凭证。
打断会停止页面播放、清理网关队列，并主动取消 AgentScope 任务；浏览器仍以重建会话实现隔离。
首次 MCP 建连时立即取消的清理异常尚未解决；写操作仍需确认，测试页尚不提供确认按钮。

## 最新打断与确认（2026-10-01，覆盖前文旧说明）
播放时可按住说话打断，按“打断语音”也可中止录音；不再重建连接，所以可以继续同一会话。
写操作会播报说明和参数，回答“确认执行”批准，回答“取消”拒绝。无需网页弹窗。
停止播放不会自动拒绝待确认操作；请用语音明确取消。过期确认不能重放。
