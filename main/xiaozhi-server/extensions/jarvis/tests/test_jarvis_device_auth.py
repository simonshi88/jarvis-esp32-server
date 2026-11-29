import os
import unittest
from unittest.mock import patch
from extensions.jarvis.device_auth import DEFAULT_NAME, bound_device, device_admin_token, device_name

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

    def test_device_name_from_whitelist(self):
        config={"jarvis_admin_devices":[
            {"device_id":"aa:bb:cc:dd:ee:ff","client_id":"c1","name":"客厅小智"},
            {"device_id":"11:22:33:44:55:66","client_id":"c2"}]}
        named=bound_device(config,{"device-id":"AA:BB:CC:DD:EE:FF","client-id":"c1"})
        self.assertEqual(device_name(named),"客厅小智")
        unnamed=bound_device(config,{"device-id":"11:22:33:44:55:66","client-id":"c2"})
        self.assertEqual(device_name(unnamed),DEFAULT_NAME)
        self.assertIsNone(bound_device(config,{"device-id":"aa:bb:cc:dd:ee:ff","client-id":"c2"}))
        self.assertEqual(device_name({"name":"x"*40}),"x"*32)
