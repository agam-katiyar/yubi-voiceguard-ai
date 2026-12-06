"""Run the local operator stack with private, persistent, randomly generated credentials."""

import argparse
import json
import os
from pathlib import Path
import sys
import tempfile

from voiceguard.settings import Settings


def config(directory: Path):
    directory.mkdir(mode=0o700, parents=True, exist_ok=True)
    target = directory / "config.json"
    if not target.exists():
        data = Settings.demo_env(directory / "audit.sqlite")
        # Publish only the complete file. Concurrent console and API starts converge on one set of keys.
        with tempfile.NamedTemporaryFile(dir=directory, mode="w", delete=False) as tmp:
            json.dump(data, tmp)
        try:
            os.link(tmp.name, target)
        except FileExistsError:
            pass
        finally:
            Path(tmp.name).unlink()
    return json.loads(target.read_text())


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("operation", choices=["serve", "dashboard", "seed"])
    args = parser.parse_args()
    data = config(Path(".local").resolve())
    creds = json.loads(data["VG_TENANTS_JSON"])["demo"]
    env = os.environ.copy()
    if args.operation == "serve":
        env.update(data)
        cmd = [
            "-m",
            "uvicorn",
            "voiceguard.api:create_app",
            "--factory",
            "--host",
            "127.0.0.1",
            "--port",
            "8765",
            "--no-access-log",
            "--timeout-keep-alive",
            "5",
            "--backlog",
            "64",
            "--limit-concurrency",
            "64",
        ]
    elif args.operation == "dashboard":
        env["VG_API_TOKEN"] = creds["token"]
        cmd = ["-m", "streamlit", "run", "dashboard/app.py"]
    else:
        env.update(VG_API_TOKEN=creds["token"], VG_COLLECTOR_KEY=creds["collector_key"])
        cmd = ["-m", "scripts.demo", "--seed-live"]
    os.execve(sys.executable, [sys.executable, *cmd], env)


if __name__ == "__main__":
    main()
