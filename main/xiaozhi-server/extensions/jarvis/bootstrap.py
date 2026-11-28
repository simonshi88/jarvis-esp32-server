"""Jarvis launcher; all upstream startup remains owned by app.main."""
import asyncio
import os
from pathlib import Path
from dotenv import load_dotenv
SERVER_ROOT = Path(__file__).resolve().parents[2]


def gateway_env_file(server_root: Path = SERVER_ROOT) -> Path | None:
    """Token file: JARVIS_GATEWAY_ENV, else <Jarvis root>/.gateway.env in a dev checkout.

    In Docker the tokens arrive as environment variables and there is no such file.
    """
    explicit = os.getenv("JARVIS_GATEWAY_ENV")
    if explicit:
        return Path(explicit)
    parents = server_root.parents
    return parents[2] / ".gateway.env" if len(parents) > 2 else None


def main():
    os.chdir(SERVER_ROOT)
    env_file = gateway_env_file()
    if env_file is not None and env_file.is_file():
        load_dotenv(env_file)
    from app import main as server_main
    asyncio.run(server_main())
