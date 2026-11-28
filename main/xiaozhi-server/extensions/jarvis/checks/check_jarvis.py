"""Run a real two-turn AgentScope integration check (uses configured model API)."""
import os
from pathlib import Path
from uuid import uuid4
from dotenv import load_dotenv
from extensions.jarvis.provider import LLMProvider
ROOT = Path(__file__).resolve().parents[3]
load_dotenv(ROOT.parents[2] / ".gateway.env")
provider = LLMProvider({"url": os.getenv("JARVIS_AGENT_URL", "http://127.0.0.1:18080/gateway/chat")})
session = "check-" + uuid4().hex
for text in ["记住测试代号蓝鲸，只回答收到。", "刚才的测试代号是什么？只回答代号。"]:
    print("User:", text)
    print("Agent:", "".join(item for item in provider.response(session, [{"role": "user", "content": text}]) if isinstance(item, str)))
