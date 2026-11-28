import json
import os
import unittest
from unittest.mock import patch
import httpx
from extensions.jarvis.provider import LLMProvider


class JarvisAdapterTests(unittest.TestCase):
    def setUp(self):
        self.env = patch.dict(os.environ, {"JARVIS_GATEWAY_TOKEN": "x" * 48})
        self.env.start()
        self.addCleanup(self.env.stop)

    def invoke(self, handler, dialogue=None):
        client = httpx.Client(transport=httpx.MockTransport(handler))
        with patch("extensions.jarvis.provider.httpx.Client", return_value=client):
            return list(LLMProvider({}).response("session-1", dialogue or [{"role": "user", "content": "hi"}]))

    def test_only_current_text_forwarded(self):
        def handler(request):
            self.assertEqual(request.headers["Authorization"], "Bearer " + "x" * 48)
            self.assertEqual(json.loads(request.content), {"session_id": "session-1", "text": "new", "schema_version": 2})
            return httpx.Response(200, text='{"type":"speech.ready","text":"answer"}\n{"type":"done"}\n')
        self.assertEqual(self.invoke(handler, [{"role":"system","content":"ignored"},
            {"role":"user","content":"old"}, {"role":"assistant","content":"old answer"},
            {"role":"user","content":"new"}]), ["answer"])

    def test_incomplete_stream_is_an_error(self):
        with self.assertRaisesRegex(RuntimeError, "without completion"):
            self.invoke(lambda request: httpx.Response(200, text='{"type":"speech.ready","text":"partial"}\n'))

    def test_server_error_and_auth_rejected(self):
        with self.assertRaisesRegex(RuntimeError, "reply failed"):
            self.invoke(lambda request: httpx.Response(200, text='{"type":"error"}\n'))
        with self.assertRaises(httpx.HTTPStatusError):
            self.invoke(lambda request: httpx.Response(401))

    def test_no_functions(self):
        with self.assertRaisesRegex(RuntimeError, "nointent"):
            LLMProvider({}).response_with_functions()

if __name__ == "__main__":
    unittest.main()
