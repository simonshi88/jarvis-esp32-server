import os
import unittest
from pathlib import Path
from unittest import mock

from extensions.jarvis.bootstrap import gateway_env_file


class GatewayEnvFileTest(unittest.TestCase):
    def test_dev_checkout_uses_jarvis_root(self):
        root = Path("/mnt/d/code/Jarvis/xiaozhi-esp32-server/main/xiaozhi-server")
        with mock.patch.dict(os.environ, {}, clear=True):
            self.assertEqual(gateway_env_file(root), Path("/mnt/d/code/Jarvis/.gateway.env"))

    def test_container_root_has_no_file(self):
        with mock.patch.dict(os.environ, {}, clear=True):
            self.assertIsNone(gateway_env_file(Path("/app")))

    def test_explicit_path_wins(self):
        with mock.patch.dict(os.environ, {"JARVIS_GATEWAY_ENV": "/run/gateway.env"}):
            self.assertEqual(gateway_env_file(Path("/app")), Path("/run/gateway.env"))


if __name__ == "__main__":
    unittest.main()
