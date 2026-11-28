"""Compatibility entry point; implementation lives in extensions/jarvis/checks."""
import asyncio
if __name__ == "__main__":
    from extensions.jarvis.checks.check_device import main
    asyncio.run(main())
