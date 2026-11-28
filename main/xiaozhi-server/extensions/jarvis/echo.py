"""ASR text echo: no Agent, model, business tools, or HTTP calls."""
MODES = {"agent", "echo"}

def validate_mode(value):
    if not isinstance(value, str) or value not in MODES:
        raise ValueError("Unknown speech test mode")
    return value

def reply(text):
    yield {"type": "meta", "agent_id": "asr_tts_echo", "test_mode": True,
           "identity_bound": False, "test_admin": False}
    yield {"type": "display.final", "text": text}
    yield text
