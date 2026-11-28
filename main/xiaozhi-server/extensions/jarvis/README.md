> Jarvis 总文档：[架构](../../../../../docs/ARCHITECTURE.md) · [项目与环境](../../../../../docs/PROJECTS.md) · [运行手册](../../../../../docs/OPERATIONS.md)。

# Jarvis 扩展维护说明

新增功能集中在本目录。上游继续负责 OTA、WebSocket、Session、Opus、ASR、TTS；扩展负责连接 AgentScope、双文本输出、测试页面、设备授权与打断转发。AgentScope 内的业务工具、确认流程和记忆仍在 agentscope 项目，不复制进网关。

## 启动与测试页面

在 WSL 中运行：

```bash
cd /mnt/d/code/Jarvis
./jarvis.sh start      # 也可 stop / restart / status / logs
```

测试页面：http://localhost:18003/xiaozhi/test/ 。地址、原配置和鉴权方式不变。
网关独立启动仍用 `main/xiaozhi-server/.venv/bin/python run_jarvis.py`（先进入该目录，AgentScope 需已启动）。
详见 [部署配置](docs/LOCAL_SETUP.md)、[浏览器测试](docs/BROWSER_TEST.md)、[硬件验证](docs/HARDWARE_READINESS.md)。

## 服务器部署（Docker）

`deploy/` 下是常驻部署用的镜像和 compose：网关容器发布 18000（设备 WebSocket）、18003（OTA），加入 Home Jarvis 的 Docker 网络并调用 `http://app:8000/gateway/chat`。

```bash
cd main/xiaozhi-server
cp <你的配置> data/.config.yaml        # 改 server.websocket 为服务器地址，Jarvis url 为 http://app:8000/gateway/chat
cp extensions/jarvis/deploy/gateway.env.example extensions/jarvis/deploy/.gateway.env   # 填与 AgentScope 相同的 token
mkdir -p tmp
cd extensions/jarvis/deploy && docker compose up -d --build
```

`data/` 和 `.gateway.env` 不进镜像也不进 git。

## 文件职责

| 位置 | 职责 |
|---|---|
| `provider.py` | AgentScope HTTP 流客户端，转发口语文本与展示事件 |
| `hooks.py` | 连接生命周期、取消、录音开始、事件分流、HTTP 路由挂载 |
| `device_auth.py` | 本地设备管理员绑定 |
| `browser_test.py`、`speech_static/` | 浏览器麦克风测试与页面资源 |
| `bootstrap.py` | 开发机上加载 Jarvis 根目录 `.gateway.env`（存在时，或 `JARVIS_GATEWAY_ENV` 指定），再调用上游 app.main |
| `deploy/` | Dockerfile、compose 与 token 模板 |
| `tests/` | 不调用云端的扩展回归测试 |
| `checks/` | 接入点检查和实际服务联通检查 |
| `requirements-*.txt` | 本地部署与测试依赖清单 |

只在使用 Jarvis LLM 时启用对话相关钩子；其他 LLM 保持上游行为。测试页面是否挂载由原 browser_test 配置控制。没有新增常驻服务，也没有通过运行时 monkey patch 替换上游类。

## 与上游的接入边界

上游已有文件仅保留以下五处文件的显式调用，具体变更见 `upstream-hooks.patch`：

- `core/connection.py`：连接授权、请求参数、展示/口语分流、旧轮次退出、连接关闭取消。
- `core/http_server.py`：测试页面路由注册。
- `core/handle/abortHandle.py`：取消 AgentScope 并使旧轮次失效。
- `core/handle/textHandler/abortMessageHandler.py`：可选录音清理与确认消息。
- `core/handle/textHandler/listenMessageHandler.py`：开始新录音时打断播放。

另有新增的 `core/providers/llm/jarvis/jarvis.py`，只重新导出扩展 LLMProvider，供上游原有 provider 工厂发现。原 `run_jarvis.py`、`check_*.py`、根依赖清单和两份说明文件保留兼容入口，实际实现已迁入本目录。

## 升级步骤

当前钩子补丁基于上游提交 `788f5301`。本次没有执行 git pull，也没有更改私有配置。

1. 先提交/备份本地代码和未跟踪的整个扩展目录；私有 `.gateway.env`、`data/.config.yaml`、AgentScope `.env` 单独妥善备份，不提交凭据。当前仓库存在大量原有换行差异，升级前应单独核对。
2. 在独立分支执行 `git fetch`，检查目标版本，再合并上游。新增功能目录通常不冲突，但五个接入文件可能需要手工解决冲突。
3. 保留这些显式钩子及 provider 发现入口。`upstream-hooks.patch` 用于查看/迁移旧基线接入点，不能盲目重复应用；可先 `git apply --check main/xiaozhi-server/extensions/jarvis/upstream-hooks.patch` 检查是否适用。
4. 在网关目录运行以下检查：

```bash
.venv/bin/python extensions/jarvis/checks/check_upstream.py
.venv/bin/python -m unittest discover -s extensions/jarvis/tests -t . -v
```

5. 启动两个服务后运行实际检查（会调用已配置的云 ASR/LLM/TTS）：

```bash
.venv/bin/python -m extensions.jarvis.checks.check_browser
.venv/bin/python -m extensions.jarvis.checks.check_interrupt
```

静态检查只验证钩子仍存在，不能证明上游语义兼容。真实检查通过后，还应使用 ESP32 验证录音、播报、打断、重新连接，再切换日常服务。不要通过删除原项目功能或复制一套 core 来规避冲突。


纯 ASR/TTS 回读现已支持：[模式选择与独立启动](docs/ECHO_MODE.md)。
