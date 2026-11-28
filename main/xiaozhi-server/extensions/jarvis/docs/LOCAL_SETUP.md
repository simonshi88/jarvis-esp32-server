> 当前全局架构和文件职责统一见 [总架构](../../../../../../docs/ARCHITECTURE.md) 与 [文件索引](../../../../../../docs/FILE_GUIDE.md)。本页保留 WSL 部署操作细节。

## 本地 Jarvis 版本启动（WSL）

本目录已接入 AgentScope：小智服务负责 OTA、WebSocket、ASR 和 TTS，AgentScope 负责
AI 对话与业务工具。日常运行只需启动下面两个服务，不需要启动上游 Java 管理端。
所有命令在 **WSL 的 Bash 终端**中执行，不要使用 Windows Python。

### 0. 配置 WSL Python 虚拟环境

**网关的 `.venv` 在 `main/xiaozhi-server/.venv`，不在仓库根目录。**
当前环境已配置并验证：WSL Python 3.10.20，运行依赖检查通过。
AgentScope 使用自己的虚拟环境，不要共用。

已有环境直接激活：

```bash
cd /mnt/d/code/Jarvis/xiaozhi-esp32-server/main/xiaozhi-server
source .venv/bin/activate
python --version
which python
# 应指向当前目录的 .venv/bin/python
python run_jarvis.py
```

上面的启动命令需要先启动下一节说明的 AgentScope 服务。退出环境用 `deactivate`。
后续章节直接使用 `.venv/bin/python`，效果与激活后运行 `python` 相同。

首次部署或缺少环境时，在 WSL 中配置（本机已安装 `uv`）：

```bash
cd /mnt/d/code/Jarvis/xiaozhi-esp32-server/main/xiaozhi-server
# 系统音频依赖；首次部署执行，需要 sudo 权限
sudo apt-get update
sudo apt-get install -y libopus0 ffmpeg

# 创建 Python 3.10 环境；已有可用环境不会重复创建
uv python install 3.10
test -x .venv/bin/python || uv venv --python 3.10 .venv

# 当前使用云 ASR/TTS + Jarvis，不需要下载本地大模型依赖
uv pip install --python .venv/bin/python -r extensions/jarvis/requirements-cloud.lock.txt
# 测试依赖
uv pip install --python .venv/bin/python -r extensions/jarvis/requirements-test.txt
uv pip check --python .venv/bin/python
```

若 WSL 提示找不到 `uv`，本机可使用 `/home/simon/.local/bin/uv`，或先执行
`export PATH="$HOME/.local/bin:$PATH"`。虚拟环境不会代替 `.env` 和 `.config.yaml`
中的云 API、数据库等配置；配置位置见下文。
不要在 PowerShell 中创建 Windows `.venv`，也不要把另一台电脑的虚拟环境直接复制过来。

### 1. 启动前检查

当前目录：

- 网关：`/mnt/d/code/Jarvis/xiaozhi-esp32-server/main/xiaozhi-server`
- AgentScope：`/mnt/d/code/Jarvis/agentscope`
- 两边各有自己的 `.venv`，按下方命令使用，不能混用。

先查看端口，已有服务时不要重复启动：

```bash
ss -ltnp | grep -E ':(18000|18003|18080)\b'
```

AgentScope 依赖已配置的 PostgreSQL、Redis，以及业务工具服务。确保这些服务可用；
数据库、Redis 和模型配置见 `agentscope/.env`。网关依赖已配置的云 ASR/TTS API。
本机虚拟环境及配置已准备好，日常启动不需要重新安装依赖。

### 2. 终端一：启动 AgentScope

```bash
cd /mnt/d/code/Jarvis/agentscope
mkdir -p var
set -o pipefail
PYTHONUNBUFFERED=1 .venv/bin/python -c 'from agent.web import main; main()' 2>&1 | tee -a var/gateway-integration.log
```

看到 `Uvicorn running on ...:18080` 后保持终端打开。
在 `agentscope/.env` 中设置 Agent 模式，修改后重启 AgentScope：

```dotenv
JARVIS_VOICE_TEST_MODE=false
```

- `false`：真实 Home Jarvis 工作流，使用 AgentScope 2.0.8。
- `true`：独立、无业务工具的语音测试 Agent。

### 3. 终端二：启动小智网关

```bash
cd /mnt/d/code/Jarvis/xiaozhi-esp32-server/main/xiaozhi-server
mkdir -p tmp
set -o pipefail
PYTHONUNBUFFERED=1 .venv/bin/python run_jarvis.py 2>&1 | tee -a tmp/jarvis-startup.log
```

保持终端打开。`run_jarvis.py` 自动加载 `/mnt/d/code/Jarvis/.gateway.env`。
网关配置在 `main/xiaozhi-server/data/.config.yaml`，修改后重启网关。

| 配置 | 用途 |
| --- | --- |
| `agentscope/.env` | 模型、数据库、Redis、Agent 模式 |
| `Jarvis/.gateway.env` | 网关访问 AgentScope 的服务端凭证 |
| `data/.config.yaml` | 端口、OTA 返回地址、云 ASR/TTS、测试页面口令 |
| `JARVIS_GATEWAY_TOKEN` | 两端必须一致；不是浏览器测试口令 |
| `JARVIS_TEST_ADMIN_TOKEN` | 本地测试管理员凭证，两端一致；留空关闭，不发送给浏览器 |

配置文件包含私钥或口令，不要提交到 Git 或贴进日志。

### 4. 浏览器与硬件接入

电脑麦克风测试页：<http://localhost:18003/xiaozhi/test/>。
填写 `data/.config.yaml` 中的 `browser_test.token`，选择麦克风，连接后按住说话。
页面分别显示完整 AI 回答和实际 TTS 播报文本。当前测试页已启用管理员身份，
其 WebSocket 仅允许 localhost 访问；普通 ESP32 不继承测试页管理员权限。

同一局域网内的 ESP32，在配网页面“高级选项”填写 **OTA 地址**：

```text
http://192.168.5.42:18003/xiaozhi/ota/
```

服务会下发 `ws://192.168.5.42:18000/xiaozhi/v1/`。不要填写 `localhost`、
`18080` 或 `/xiaozhi/test/`。固件操作见 [自定义服务器设置](../../../../../docs/firmware-setting.md)。

`192.168.5.42` 是本机有线局域网地址。如果 IP 变化，需要修改 `.config.yaml` 中
`server.websocket`、重启网关，并更新硬件 OTA 地址。当前网关监听 `0.0.0.0`，
WSL 防火墙已添加 `Jarvis-Xiaozhi-LAN` 规则，仅允许 `192.168.5.0/24` 访问 TCP
`18000、18003`。不要关闭整个防火墙。

本机模拟已通过，但真实 ESP32 的跨设备网络、麦克风、扬声器和唤醒仍需实机验证。
硬件的业务用户绑定、写入确认及部分打断边界尚未完成，详见
[硬件接入验收记录](HARDWARE_READINESS.md)。

### 5. 检查与测试

在第三个 WSL 终端中执行：

```bash
# OTA 健康检查
curl --noproxy '*' http://localhost:18003/xiaozhi/ota/

cd /mnt/d/code/Jarvis/xiaozhi-esp32-server/main/xiaozhi-server
# 实际 OTA、设备握手、ASR、Agent、TTS 往返，会产生云服务调用用量
.venv/bin/python -m extensions.jarvis.checks.check_device
# 模拟电脑麦克风协议（包含页面资源和取消重连检查）
.venv/bin/python -m extensions.jarvis.checks.check_browser
# 独立适配器及页面回归测试
.venv/bin/python -m unittest extensions.jarvis.tests.test_jarvis_adapter extensions.jarvis.tests.test_browser_test
# 上游测试集；当前存在已记录的失败/跳过，并非全功能通过
.venv/bin/python -m pytest -q --tb=short
```

### 6. 查看日志、停止与重启

```bash
# 网关：识别、设备连接、音频合成
 tail -f /mnt/d/code/Jarvis/xiaozhi-esp32-server/main/xiaozhi-server/tmp/jarvis-startup.log
# AgentScope：请求、运行错误
 tail -f /mnt/d/code/Jarvis/agentscope/var/gateway-integration.log
# 业务工具与会话审计
 tail -f /mnt/d/code/Jarvis/agentscope/var/audit/events.jsonl
```

在对应启动终端按 `Ctrl+C` 停止服务，重新执行启动命令即可重启。
如果服务由后台启动，先用 `ss -ltnp` 确认端口所属 PID，核对
`ps -fp <PID>` 后再执行 `kill <PID>`；不要批量终止所有 Python 进程。
关闭 WSL 或重启电脑后需重新启动，这些命令不负责开机自启。

常见问题：

- `Address already in use`：旧服务仍占用端口，先确认并停止旧进程。
- OTA 可访问但硬件连不上：检查返回的 WS 地址，确认没有 `localhost`，再检查同网段与端口。
- Windows 访问自身局域网 IP 失败但 localhost 正常：检查 `%USERPROFILE%/.wslconfig`
  中 `[wsl2] networkingMode=mirrored` 与 `[experimental] hostAddressLoopback=true`。
  修改后需重启整个 WSL 并重新启动两个服务。本机已配置，2026-09-29 重启后 Windows
  访问局域网 OTA 返回 HTTP 200，WebSocket hello 也已验证。重启会中断所有 WSL 服务。
- 能聊天但查不到业务记录：看页面的 Agent/权限标识；`false` 只切换工作流，不自动授予硬件权限。

---


## 给本地硬件绑定测试管理员

在 `main/xiaozhi-server/tmp/jarvis-startup.log` 搜索 `conn - Headers`，
其中 `device-id` 是设备编号（通常为 MAC），`client-id` 是设备客户端标识；IP 不是设备编号。
当前已授权硬件的配置位于 `main/xiaozhi-server/data/.config.yaml`：

```yaml
jarvis_admin_devices:
  - device_id: "aa:bb:cc:dd:ee:ff"   # 你的设备 MAC
    client_id: "00000000-0000-0000-0000-000000000000"   # 你的设备 client-id
```

修改后重启网关并让设备重新连接。设备和客户端编号必须同时匹配，且服务端
`JARVIS_TEST_ADMIN_TOKEN` 有效，才会获得测试管理员权限；不匹配的设备仍为访客。
授权日志包含 `Jarvis device authorization` 和 `role=local-test-admin`。
AgentScope 还需 `JARVIS_VOICE_TEST_MODE=false`。删除对应条目、重启即可撤销。
恢复出厂设置可能改变 Client-Id，需要重新核对。编号白名单适用于当前可信局域网测试，
不是设备加密认证；不要把这一机制当作公网身份认证。写操作仍保留确认要求。
