"""Forward only the current user turn; AgentScope owns prompt and history."""
import json
import os
import uuid

import httpx


class LLMProvider:
    jarvis_extension = True
    def __init__(self, config):
        self.url = config.get("url", "http://127.0.0.1:18080/gateway/chat")
        self.token = os.environ.get(config.get("token_env", "JARVIS_GATEWAY_TOKEN"), "")

    def response(self, session_id, dialogue, **kwargs):
        text = next((m.get("content") for m in reversed(dialogue)
                     if m.get("role") == "user"), None)
        if not isinstance(text, str) or not text.strip():
            raise ValueError("Jarvis requires a non-empty user text turn")
        if kwargs.get("asr_echo", False):
            from .echo import reply
            yield from reply(text)
            return
        if len(self.token) < 32:
            raise ValueError("Missing private Jarvis gateway credential for Agent mode")
        payload = {"session_id": session_id or uuid.uuid4().hex, "text": text, "schema_version": 2}
        if kwargs.get("device_name"):
            payload["device"] = kwargs["device_name"]
        with httpx.Client(timeout=130, trust_env=False) as client:
            with client.stream("POST", self.url, json=payload,
                               headers={"Authorization": "Bearer " + self.token, "X-Jarvis-Test-Admin":kwargs.get("test_admin_token", "")}) as response:
                response.raise_for_status()
                for line in response.iter_lines():
                    if not line:
                        continue
                    event = json.loads(line)
                    if event.get("type") == "speech.ready":
                        yield event["text"]
                    elif event.get("type") in {"meta", "display.delta", "display.final"}:
                        yield event
                    elif event.get("type") == "done":
                        return
                    elif event.get("type") == "error":
                        raise RuntimeError("AgentScope reply failed")
                raise RuntimeError("AgentScope stream ended without completion")

    def cancel(self, session_id, test_admin_token=""):
        with httpx.Client(timeout=10, trust_env=False) as client:
            response = client.post(self.url.rsplit("/",1)[0]+"/cancel",
                json={"session_id":session_id,"text":"cancel"},
                headers={"Authorization":"Bearer "+self.token,"X-Jarvis-Test-Admin":test_admin_token})
            response.raise_for_status()

    def response_with_functions(self, *args, **kwargs):
        raise RuntimeError("Jarvis gateway mode requires Intent: nointent")

    def response_no_stream(self, system_prompt, user_prompt, **kwargs):
        return "".join(item for item in self.response("", [{"role": "user", "content": user_prompt}]) if isinstance(item, str))
