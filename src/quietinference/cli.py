"""Command-line entry point; no hardware access in demo mode."""

import argparse
import os
import shutil
import signal
import sys
from pathlib import Path

from . import __version__


def main():
    parser = argparse.ArgumentParser(description="QuietInference desktop dashboard")
    parser.add_argument("--version", action="version", version=__version__)
    parser.add_argument("--demo", action="store_true", help="Use simulated data; never access hardware")
    parser.add_argument("--agent-path", type=Path, help="Path to the locally built native GPU helper")
    args = parser.parse_args()
    if not args.demo:
        if sys.platform != "darwin" or os.uname().machine != "arm64" or os.geteuid() == 0:
            parser.error("Run as a normal user on Apple Silicon using scripts/Launch.command")
        if args.agent_path is None:
            parser.error("Hardware mode requires --agent-path (use scripts/Launch.command)")
        try:
            agent_path = args.agent_path.resolve(strict=True)
        except OSError as exc:
            parser.error(f"GPU helper not found: {exc}; run scripts/Setup.command")
        if not agent_path.is_file() or not os.access(agent_path, os.X_OK):
            parser.error("GPU helper is not executable; run scripts/Setup.command")
        macmon_path = shutil.which("macmon")
        if not macmon_path:
            parser.error("macmon not found; run scripts/Setup.command")

    import tkinter as tk
    from tkinter import messagebox
    from .hardware.agent import Agent, DemoAgent
    from .hardware.telemetry import Telemetry
    from .ui.app import App

    root = tk.Tk()
    root.withdraw()
    agent = telemetry = None
    try:
        if args.demo:
            agent = DemoAgent()
        else:
            agent = Agent(agent_path)
            telemetry = Telemetry(macmon_path)
        app = App(root, agent, telemetry, args.demo)
        root.deiconify()
        for sig in (signal.SIGINT, signal.SIGTERM, signal.SIGHUP):
            signal.signal(sig, lambda *_: root.after(0, app.close))
        root.mainloop()
    except Exception as exc:
        messagebox.showerror("QuietInference", str(exc))
        raise
    finally:
        if telemetry:
            telemetry.close()
        if agent:
            agent.close()
