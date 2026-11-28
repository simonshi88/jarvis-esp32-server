import os
import unittest
from types import SimpleNamespace
from unittest.mock import patch, Mock
from extensions.jarvis.provider import LLMProvider
from extensions.jarvis import hooks
from extensions.jarvis.browser_test import BrowserSession

class EchoTests(unittest.IsolatedAsyncioTestCase):
    async def test_no_credentials_or_network_needed(self):
        with patch.dict(os.environ, {"JARVIS_GATEWAY_TOKEN": ""}), patch("extensions.jarvis.provider.httpx.Client", side_effect=AssertionError("LLM must not be called")):
            provider = LLMProvider({"url":"http://127.0.0.1:1/unreachable"})
            events = list(provider.response("a", [{"role":"user","content":"今天测试语音。"}], asr_echo=True))
            self.assertEqual(events[-1], "今天测试语音。")
            self.assertEqual(events[0]["agent_id"], "asr_tts_echo")
            self.assertFalse(events[0]["test_admin"])
            with self.assertRaisesRegex(ValueError, "credential"):
                list(provider.response("b", [{"role":"user","content":"hi"}]))

    async def test_echo_does_not_get_admin_or_cancel_agent(self):
        conn=SimpleNamespace(headers={"x-jarvis-test-mode":"echo", "x-jarvis-test-admin":"secret"},
            llm=SimpleNamespace(jarvis_extension=True, cancel=Mock()), config={}, logger=Mock(), session_id="a")
        hooks.prepare_connection(conn)
        self.assertEqual(conn.jarvis_admin_token, "")
        self.assertEqual(hooks.request_options(conn), {"asr_echo":True})
        await hooks.abort(conn)
        conn.llm.cancel.assert_not_called()
        self.assertEqual(conn.jarvis_generation, 1)

    async def test_echo_never_falls_through_to_another_provider(self):
        with self.assertRaises(ValueError):
            BrowserSession(None, {"selected_module":{"LLM":"other"},"LLM":{"other":{"type":"openai"}}}, "echo")
        with self.assertRaises(ValueError):
            BrowserSession(None, {}, "invalid")
