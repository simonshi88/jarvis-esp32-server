# ESP32 接入验收（2026-09-29）

当前是 Python 网关 + AgentScope 的单模块部署，不是上游全模块部署，也未验证上游全部功能。

## 设备地址

同一局域网、服务运行、防火墙放行之后，在固件配网页面“高级选项”的 OTA 地址填：

http://192.168.5.42:18003/xiaozhi/ota/

OTA 将返回 ws://192.168.5.42:18000/xiaozhi/v1/ 。不要填 localhost，也不要填测试页地址。
当前使用电脑有线网卡地址；IP 变化需更新 data/.config.yaml 中 server.websocket 并重启网关。
建议在路由器为该网卡保留地址。固件需支持自定义 OTA；参考上游 docs/firmware-setting.md。
没有进行固件二进制下载/升级测试，OTA 验收指配置发现。

## 已测

- 上游 pytest：64 passed / 4 failed / 5 skipped，结果在 tmp/hardware-pytest.log。
- Jarvis 适配与页面独立 unittest：9 passed。
- 原生设备协议 v1：OTA、hello、文本回答、TTS Opus 解码、Opus 上传、ASR、音频回复通过。
- 更新为局域网 WS 地址后再次通过，结果在 tmp/hardware-lan-live.log。
- 本机模拟不能证明真实 ESP32 的麦克风、扬声器、AEC、唤醒、屏幕或跨主机防火墙可用。

上游测试失败说明：3 项 Jarvis HTTP MockTransport 测试被 conftest 全局替换 httpx.Client
破坏，单独 unittest 均通过；1 项测试要求 TTS 生成文件，但当前 alibl_stream 为 WebSocket
流式输出。未修改这些断言来制造通过结果。5 项跳过涉及两个导入副作用测试，以及上游
按 api_key 判断的三个 LLM 测试（当前 LLM 是 Jarvis 服务适配器，不使用该字段）。
首次运行缺 pytest/freezegun，已安装测试依赖；缺 freezegun 会被上游 shim 替代导致收集失败。

## 尚未完成 / 未部署

- 用户明确批准后，已通过 UAC 添加并核验 Jarvis-Xiaozhi-LAN 规则，仅允许
  192.168.5.0/24 → TCP 18000、18003。WSL 内局域网地址音频回环通过，Windows localhost
  OTA HTTP 200。启用 hostAddressLoopback 并重启后，Windows 通过 192.168.5.42
  访问 OTA 返回 HTTP 200，WebSocket hello 成功，原主机 IP 回环问题已解决。
  尚未完成另一台设备到本机的访问验收，不能保证硬件已可跨主机连接。
- 普通 ESP32 仍为无业务权限访客；测试页管理员权限不会自动发给硬件。设备用户绑定待接入。
- 打断已主动取消后端生成，但首次 MCP 建连期间取消仍有清理异常；浏览器打断会新建会话。
- 业务写入确认交互未接入测试页/硬件，不能假设所有工具写操作均可用。
- MQTT+UDP、管理控制台、声纹、视觉、上游独立 Memory/Intent 等未部署或未测试；
  Jarvis 的记忆、业务工具由 AgentScope 负责。

网关已监听 0.0.0.0；带管理员身份的测试 WebSocket 限定 localhost，硬件 OTA/WS 可走局域网。

## 复测命令（WSL）

```sh
cd /mnt/d/code/Jarvis/xiaozhi-esp32-server/main/xiaozhi-server
.venv/bin/python -m pytest -q --tb=short
.venv/bin/python -m unittest extensions.jarvis.tests.test_jarvis_adapter extensions.jarvis.tests.test_browser_test
.venv/bin/python -m extensions.jarvis.checks.check_device
```

## 日志

网关：tmp/jarvis-startup.log
AgentScope：/mnt/d/code/Jarvis/agentscope/var/gateway-integration.log
工具审计：/mnt/d/code/Jarvis/agentscope/var/audit/events.jsonl
