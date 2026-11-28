import os
import unittest
from unittest.mock import patch
from extensions.jarvis.device_auth import device_admin_token

class DeviceAuthorizationTests(unittest.TestCase):
    def test_exact_binding_only(self):
        config={"jarvis_admin_devices":[{"device_id":"aa:bb:cc:dd:ee:ff","client_id":"bound-client"}]}
        with patch.dict(os.environ,{"JARVIS_TEST_ADMIN_TOKEN":"x"*48}):
            self.assertEqual(device_admin_token(config,{"device-id":"AA:BB:CC:DD:EE:FF","client-id":"bound-client"}),"x"*48)
            self.assertEqual(device_admin_token(config,{"device-id":"aa:bb:cc:dd:ee:ff","client-id":"other"}),"")
            self.assertEqual(device_admin_token(config,{"device-id":"other","client-id":"bound-client"}),"")
            self.assertEqual(device_admin_token({},{}),"")
        with patch.dict(os.environ,{"JARVIS_TEST_ADMIN_TOKEN":""}):
            self.assertEqual(device_admin_token(config,{"device-id":"aa:bb:cc:dd:ee:ff","client-id":"bound-client"}),"")
