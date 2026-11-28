"""Static upgrade contract check; does not modify files or contact services."""
import ast
from pathlib import Path
ROOT = Path(__file__).resolve().parents[3]
CONTRACT = {
    "core/connection.py": ["jarvis.prepare_connection(self)", "jarvis.generation(self)",
        "jarvis.request_options(self)", "jarvis.responses(self, llm_responses, generation)",
        "jarvis.stale(self, generation)", "await jarvis.close(self)"],
    "core/http_server.py": ["register_http(app, self.config)"],
    "core/handle/abortHandle.py": ["await jarvis.abort(conn)"],
    "core/handle/textHandler/abortMessageHandler.py": ["await jarvis.reset_input(conn, msg_json)"],
    "core/handle/textHandler/listenMessageHandler.py": ["await jarvis.begin_listening(conn)"],
    "core/providers/llm/jarvis/jarvis.py": ["from extensions.jarvis.provider import LLMProvider"],
}
def main():
    errors=[]
    for filename, calls in CONTRACT.items():
        path=ROOT/filename
        if not path.exists():
            errors.append(f"Missing {filename}"); continue
        tree=ast.parse(path.read_text(encoding="utf-8"))
        normalized=ast.unparse(tree)
        for call in calls:
            if ast.unparse(ast.parse(call)) not in normalized:
                errors.append(f"Missing hook in {filename}: {call}")
    if errors:
        raise SystemExit("\n".join(errors))
    print("Jarvis upstream hook contract: PASS (static check; run unit and live checks next)")
if __name__ == "__main__": main()
