# 原文语音回读

## 仅 ASR → TTS 回读（2026-10-22）

在 WSL 中只启动网关即可，不需要 AgentScope、LLM API Key、PostgreSQL 或 Redis：

```bash
cd /mnt/d/code/Jarvis/xiaozhi-esp32-server/main/xiaozhi-server
.venv/bin/python run_jarvis.py
```

如果网关已经运行，不要重复启动。打开 http://localhost:18003/xiaozhi/test/，刷新页面，在连接前选择 **仅识别并回读：ASR → TTS（无需 LLM）**，输入原测试口令，连接后按住说话。
切换模式先断开再连接。没有新增环境变量；选择只作用于本次连接，不改变硬件和其他会话。

仍需 data/.config.yaml 中可用的云 ASR/TTS 配置与 browser_test.token。保留现有 type: jarvis 适配器、nointent 与 nomem 配置；Jarvis 适配器在回读模式只转发原文，没有模型调用。JARVIS_GATEWAY_TOKEN 只在 AI 对话模式必需；回读不需要它，也不会获取测试管理员业务权限。不要把“无需 LLM”理解为“无需 ASR/TTS 云服务”。

回读页面显示完整 ASR 原文，包括标点；上游设备普通 STT 消息会去标点。上游日志可能仍写“大模型收到用户消息”，这是共享入口的固定日志文案，不能据此认定调用了模型。

验证命令（会调用配置的云 ASR/TTS，隔离临时端口，禁止 Agent HTTP）：

```bash
.venv/bin/python -m extensions.jarvis.checks.check_echo
```

选择 **AI 对话** 时恢复原链路，由 agentscope/.env 中 JARVIS_VOICE_TEST_MODE 决定测试 Agent 或真实工作流。

## 本次验证状态

2026-10-22：19 项扩展测试、上游接入静态检查和页面 JavaScript 语法检查通过；独立网关页面已启动。真实云回读两次复测均在百炼 TTS WebSocket 握手超时，未能完成当日端到端播报验证。检查日志为网关 tmp/echo-check.log、tmp/echo-check-retry.log。
