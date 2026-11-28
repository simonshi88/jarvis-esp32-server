import json
import unittest
from unittest.mock import patch

from aiohttp import ClientSession, WSServerHandshakeError, WSMsgType, web
from aiohttp.test_utils import TestServer
from extensions.jarvis.browser_test import register_browser_test

TOKEN = "browser-only-test-token"


class BrowserTests(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        app = web.Application()
        register_browser_test(app, {"browser_test": {"token": TOKEN}, "selected_module":{"LLM":"Jarvis"}, "LLM":{"Jarvis":{"type":"jarvis"}}})
        self.server = TestServer(app)
        await self.server.start_server()
        self.client = ClientSession()

    async def asyncTearDown(self):
        await self.client.close()
        await self.server.close()

    def url(self, path="/xiaozhi/test/ws"):
        return str(self.server.make_url(path))

    async def test_assets_are_gateway_local_and_path_is_bounded(self):
        for name in ["", "app.js", "capture.js", "style.css"]:
            async with self.client.get(self.url("/xiaozhi/test/" + name)) as response:
                self.assertEqual(response.status, 200)
                content = await response.text()
                self.assertNotIn(TOKEN, content)
                if not name:
                    self.assertIn('id="answer"', content)
                    self.assertIn('id="microphone"', content)
        async with self.client.get(self.url("/xiaozhi/test/config.yaml")) as response:
            self.assertEqual(response.status, 404)
        async with self.client.get(self.url("/xiaozhi/test"), allow_redirects=False) as response:
            self.assertEqual(response.status, 302)

    async def test_foreign_origin_rejected(self):
        with self.assertRaises(WSServerHandshakeError) as error:
            await self.client.ws_connect(self.url(), origin="https://foreign.invalid")
        self.assertEqual(error.exception.status, 403)

    async def test_bad_auth_never_reaches_device(self):
        with patch("extensions.jarvis.browser_test.BrowserSession.connect") as connect:
            for auth in [{"type":"auth","token":"wrong"}, [], {"type":"auth","token":42}]:
                async with self.client.ws_connect(self.url()) as ws:
                    await ws.send_json(auth)
                    event = await ws.receive()
                    self.assertEqual(event.type, WSMsgType.CLOSE)
                    self.assertEqual(ws.close_code, 1008)
            connect.assert_not_called()

    async def test_authenticated_session_and_capacity(self):
        async def fake_loop(session):
            await session.browser.send_json({"type":"ready"})
            await session.browser.receive()
        with patch("extensions.jarvis.browser_test.BrowserSession.loop", fake_loop):
            one = await self.client.ws_connect(self.url())
            two = await self.client.ws_connect(self.url())
            try:
                for ws in [one,two]:
                    await ws.send_json({"type":"auth","token":TOKEN})
                    self.assertEqual((await ws.receive_json())["type"], "ready")
                with self.assertRaises(WSServerHandshakeError) as error:
                    await self.client.ws_connect(self.url())
                self.assertEqual(error.exception.status, 503)
            finally:
                await one.close()
                await two.close()

    async def test_echo_mode_authenticated_and_validated(self):
        async def fake_loop(session):
            await session.browser.send_json({"mode":session.mode})
        with patch("extensions.jarvis.browser_test.BrowserSession.loop", fake_loop):
            async with self.client.ws_connect(self.url()) as ws:
                await ws.send_json({"type":"auth","token":TOKEN,"mode":"echo"})
                self.assertEqual((await ws.receive_json())["mode"], "echo")
            async with self.client.ws_connect(self.url()) as ws:
                await ws.send_json({"type":"auth","token":TOKEN,"mode":"unknown"})
                self.assertEqual((await ws.receive()).type, WSMsgType.CLOSE)
                self.assertEqual(ws.close_code,1008)

    async def test_disabled_without_test_credential(self):
        app = web.Application()
        register_browser_test(app, {})
        self.assertEqual(len(list(app.router.routes())), 0)

if __name__ == "__main__":
    unittest.main()
