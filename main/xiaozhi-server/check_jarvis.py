"""Compatibility entry point; implementation lives in extensions/jarvis/checks."""
import runpy
if __name__ == "__main__":
    runpy.run_module("extensions.jarvis.checks.check_jarvis", run_name="__main__")
