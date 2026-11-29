import unittest
from types import SimpleNamespace
from unittest.mock import AsyncMock, Mock, patch
from extensions.jarvis import hooks

class HookTests(unittest.IsolatedAsyncioTestCase):
    def conn(self, enabled=True):
        return SimpleNamespace(llm=SimpleNamespace(jarvis_extension=enabled, cancel=Mock()),
            config={}, headers={}, client_abort=False, session_id="test", logger=Mock(),
            asr=SimpleNamespace(close=AsyncMock()), reset_audio_states=Mock(),
            websocket=SimpleNamespace(send=AsyncMock()))

    async def test_other_provider_unchanged(self):
        conn=self.conn(False)
        self.assertEqual(hooks.request_options(conn), {})
        self.assertEqual(list(hooks.responses(conn, iter(["text"]), 0)), ["text"])
        await hooks.abort(conn)
        await hooks.reset_input(conn, {"reset_input": True})
        conn.llm.cancel.assert_not_called()
        conn.asr.close.assert_not_awaited()

    async def test_abort_invalidates_generation_and_cancels(self):
        conn=self.conn()
        await hooks.abort(conn)
        self.assertTrue(hooks.stale(conn, 0))
        conn.llm.cancel.assert_called_once_with("test", "")
        self.assertEqual(list(hooks.responses(conn, iter(["old"]), 0)), [])

    async def test_reset_ack_after_asr_cleanup(self):
        conn=self.conn()
        await hooks.reset_input(conn, {"reset_input": True})
        conn.asr.close.assert_awaited_once()
        conn.reset_audio_states.assert_called_once()
        conn.websocket.send.assert_awaited_once_with('{"type": "jarvis_abort_ack"}')

    async def test_display_never_becomes_tts(self):
        conn=self.conn(); conn.features={}
        closed=[]
        def source():
            try:
                yield {"type":"display.delta", "text":"full answer"}
                yield "spoken answer"
            finally: closed.append(True)
        self.assertEqual(list(hooks.responses(conn, source(), 0)), ["spoken answer"])
        self.assertEqual(closed, [True])

    async def test_header_removed_before_logging(self):
        conn=self.conn(); conn.headers={"x-jarvis-test-admin":"secret"}
        with patch.object(hooks, "device_admin_token", return_value=""):
            hooks.prepare_connection(conn)
        self.assertNotIn("x-jarvis-test-admin", conn.headers)
        self.assertEqual(hooks.request_options(conn), {"test_admin_token":"secret"})

    async def test_bound_device_sends_its_name(self):
        conn=self.conn(); conn.headers={"device-id":"aa:bb:cc:dd:ee:ff","client-id":"c1"}
        conn.config={"jarvis_admin_devices":[{"device_id":"aa:bb:cc:dd:ee:ff","client_id":"c1","name":"客厅小智"}]}
        with patch.dict("os.environ", {"JARVIS_TEST_ADMIN_TOKEN":"x"*48}):
            hooks.prepare_connection(conn)
        self.assertEqual(hooks.request_options(conn), {"test_admin_token":"x"*48, "device_name":"客厅小智"})
