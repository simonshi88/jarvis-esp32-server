"""Small explicit integration surface between upstream server and Jarvis.

No monkey patches. Keep every assumption covered by extension contract tests.
"""
import asyncio
import json
import uuid
from .device_auth import bound_device, device_admin_token, device_name

def enabled(conn):
    if getattr(getattr(conn, "llm", None), "jarvis_extension", False):
        return True
    config = getattr(conn, "config", {})
    selected = config.get("selected_module", {}).get("LLM")
    return config.get("LLM", {}).get(selected, {}).get("type") == "jarvis"

def prepare_connection(conn):
    conn.jarvis_echo = conn.headers.pop("x-jarvis-test-mode", "agent") == "echo"
    credential = conn.headers.pop("x-jarvis-test-admin", "")
    conn.jarvis_admin_token = ""
    conn.jarvis_device_name = ""
    if not enabled(conn) or conn.jarvis_echo:
        return
    bound = device_admin_token(conn.config, conn.headers)
    conn.jarvis_admin_token = bound or credential
    if bound:
        # A named home device speaks for the family (AgentScope lan identity).
        conn.jarvis_device_name = device_name(bound_device(conn.config, conn.headers))
        conn.logger.info("Jarvis device authorization: device_id={}, name={}, role=family",
                         conn.headers.get("device-id"), conn.jarvis_device_name)

def generation(conn):
    return getattr(conn, "jarvis_generation", 0)

def stale(conn, expected_generation):
    return enabled(conn) and (conn.client_abort or generation(conn) != expected_generation)


def request_options(conn):
    if not enabled(conn):
        return {}
    if getattr(conn, "jarvis_echo", False):
        return {"asr_echo": True}
    options = {"test_admin_token": getattr(conn, "jarvis_admin_token", "")}
    if getattr(conn, "jarvis_device_name", ""):
        options["device_name"] = conn.jarvis_device_name
    return options

def responses(conn, source, expected_generation):
    if not enabled(conn):
        yield from source
        return
    try:
        for response in source:
            if conn.client_abort or generation(conn) != expected_generation:
                return
            if isinstance(response, dict) and response.get("type") in {"meta", "display.delta", "display.final"}:
                if (conn.features or {}).get("jarvis_display"):
                    asyncio.run_coroutine_threadsafe(conn.websocket.send(json.dumps({"type":"jarvis", "event":response},ensure_ascii=False)), conn.loop).result(timeout=5)
                continue
            yield response
    finally:
        close = getattr(source, "close", None)
        if close: close()

async def cancel(conn):
    if not enabled(conn) or getattr(conn, "jarvis_echo", False): return
    llm = getattr(conn, "llm", None)
    if llm and hasattr(llm, "cancel"):
        try:
            await asyncio.to_thread(llm.cancel, conn.session_id, getattr(conn, "jarvis_admin_token", ""))
        except Exception:
            conn.logger.warning("AgentScope cancellation request failed")

async def abort(conn):
    if not enabled(conn): return
    conn.jarvis_generation = generation(conn) + 1
    conn.sentence_id = uuid.uuid4().hex
    await cancel(conn)

async def close(conn):
    if not enabled(conn): return
    conn.client_abort = True
    await cancel(conn)

async def begin_listening(conn):
    if not enabled(conn): return
    if conn.client_is_speaking:
        from core.handle.abortHandle import handleAbortMessage
        await handleAbortMessage(conn)
    if conn.client_listen_mode == "manual":
        conn.just_woken_up = False

async def reset_input(conn, message):
    if not enabled(conn) or not message.get("reset_input"): return
    task = getattr(conn.asr, "forward_task", None)
    if task and not task.done():
        task.cancel()
        await asyncio.gather(task, return_exceptions=True)
    if conn.asr and hasattr(conn.asr, "close"):
        await conn.asr.close()
    conn.reset_audio_states()
    await conn.websocket.send(json.dumps({"type":"jarvis_abort_ack"}))


def register_http(app, config):
    from .browser_test import register_browser_test
    register_browser_test(app, config)
