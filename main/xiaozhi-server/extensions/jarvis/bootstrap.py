"""Jarvis launcher; all upstream startup remains owned by app.main."""
import asyncio
import os
from pathlib import Path
from dotenv import load_dotenv
SERVER_ROOT = Path(__file__).resolve().parents[2]

def main():
    os.chdir(SERVER_ROOT)
    load_dotenv(SERVER_ROOT.parents[2] / ".gateway.env")
    from app import main as server_main
    asyncio.run(server_main())
