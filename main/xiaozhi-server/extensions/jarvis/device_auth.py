"""Explicit local device bindings; identifiers are not cryptographic credentials.

A whitelisted (device-id + client-id) device is a trusted home device. AgentScope
treats it as the family identity and tags its conversations with the device name.
"""
import os

DEFAULT_NAME = "小智设备"


def bound_device(config, headers):
    """Return the jarvis_admin_devices entry matching both ids, or None."""
    device = str(headers.get("device-id", "")).strip().lower()
    client = str(headers.get("client-id", "")).strip()
    if not device or not client:
        return None
    for entry in config.get("jarvis_admin_devices", []) or []:
        if not isinstance(entry, dict):
            continue
        expected_device = str(entry.get("device_id", "")).strip().lower()
        expected_client = str(entry.get("client_id", "")).strip()
        if device == expected_device and client == expected_client:
            return entry
    return None


def device_name(entry):
    """Display name for a bound device (``name`` in the whitelist entry)."""
    name = str((entry or {}).get("name") or DEFAULT_NAME).strip()
    return "".join(ch for ch in name if ch.isprintable())[:32] or DEFAULT_NAME


def device_admin_token(config, headers):
    if bound_device(config, headers) is None:
        return ""
    token = os.getenv("JARVIS_TEST_ADMIN_TOKEN", "")
    return token if len(token) >= 32 else ""
