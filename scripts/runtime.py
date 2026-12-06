"""Local test server on a pre-bound ephemeral socket, with finite startup and shutdown."""

from contextlib import contextmanager
import json
import os
from pathlib import Path
import socket
import subprocess
import sys
import time

import httpx
from voiceguard.models import Trace
from voiceguard.settings import Settings
from voiceguard.trust import signature


def envelope(payload: dict, key: str) -> dict:
    trace = Trace.model_validate(payload)
    data = {"trace": trace.model_dump(mode="json")}
    if trace.complete or any(e.kind != "turn" for e in trace.events):
        data["signature"] = signature(trace, key.encode())
    return data


@contextmanager
def server(database: Path):
    env = Settings.demo_env(database)
    credential = json.loads(env["VG_TENANTS_JSON"])["demo"]
    with socket.socket() as listener:
        listener.bind(("127.0.0.1", 0))
        listener.listen(128)
        url = "http://127.0.0.1:" + str(listener.getsockname()[1])
        command = [sys.executable, "-m", "scripts.runtime", str(listener.fileno())]
        process = subprocess.Popen(command, env=os.environ | env, pass_fds=(listener.fileno(),))
        try:
            with httpx.Client(
                base_url=url,
                headers={"Authorization": "Bearer " + credential["token"]},
                timeout=8,
                trust_env=False,
            ) as client:
                deadline = time.monotonic() + 15
                while time.monotonic() < deadline:
                    if process.poll() is not None:
                        raise RuntimeError("API exited during startup")
                    try:
                        if client.get("/health", timeout=0.5).is_success:
                            break
                    except httpx.TransportError:
                        pass
                    time.sleep(0.05)
                else:
                    raise TimeoutError("API startup timed out")
                yield client, credential
        finally:
            process.terminate()
            try:
                process.wait(timeout=5)
            except subprocess.TimeoutExpired:
                process.kill()
                process.wait()


if __name__ == "__main__":
    import uvicorn

    config = uvicorn.Config("voiceguard.api:create_app", factory=True, access_log=False, log_level="warning")
    with socket.socket(fileno=int(sys.argv[1])) as inherited:
        uvicorn.Server(config).run(sockets=[inherited])
