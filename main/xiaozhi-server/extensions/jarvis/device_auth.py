"""Explicit local device bindings; identifiers are not cryptographic credentials."""
import os

def device_admin_token(config, headers):
    device = str(headers.get("device-id", "")).strip().lower()
    client = str(headers.get("client-id", "")).strip()
    entries = config.get("jarvis_admin_devices", [])
    for entry in entries:
        if not isinstance(entry, dict):
            continue
        expected_device = str(entry.get("device_id", "")).strip().lower()
        expected_client = str(entry.get("client_id", "")).strip()
        if device and client and device == expected_device and client == expected_client:
            token = os.getenv("JARVIS_TEST_ADMIN_TOKEN", "")
            return token if len(token) >= 32 else ""
    return ""
