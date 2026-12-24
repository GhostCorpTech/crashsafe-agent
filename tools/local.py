"""Run a key-free local UI against two fresh, isolated Postgres instances."""

import argparse
import os
from contextlib import ExitStack
from pathlib import Path
from threading import Thread
from uuid import uuid4

import uvicorn

from crashsafe.api import create_api
from crashsafe.db import ROOT
from crashsafe.runner import Runner
from eval.harness import Lab
from eval.postgres import Postgres


def main():
    parser = argparse.ArgumentParser(description="Run an ephemeral loopback-only simulation")
    parser.add_argument("--pg-bin", type=Path)
    parser.add_argument("--port", type=int, default=8080)
    args = parser.parse_args()
    if not (ROOT / "web/dist/index.html").is_file():
        parser.error("build the web interface first: npm run build --prefix web")
    path = ROOT / ".runtime" / "stand" / str(uuid4())
    path.mkdir(parents=True)
    with ExitStack() as stack:
        first, second = (
            stack.enter_context(Postgres(path, k, args.pg_bin)) for k in ("agent", "gateway")
        )
        lab = stack.enter_context(Lab(first.dsn, second.dsn))
        os.environ.update(
            {
                "AGENT_DSN": first.dsn,
                "GATEWAY_URL": lab.gateway_url,
                "PROXY_URL": lab.proxy_url,
                "OBSERVER_URL": lab.observer_url,
                "WEB_DIST": str(ROOT / "web/dist"),
                "OBSERVER_TOKEN": lab.observer.headers["Authorization"].split()[1],
                "CONTROL_TOKEN": lab.gateway.headers["Authorization"].split()[1],
                "PROXY_CONTROL_TOKEN": lab.proxy_client.headers["Authorization"].split()[1],
                "DEMO_LIVE_ENABLED": "false",
            }
        )
        supervisor = Runner()
        thread = Thread(target=supervisor.serve, daemon=True)
        thread.start()
        try:
            server = uvicorn.Server(
                uvicorn.Config(
                    create_api(),
                    host="127.0.0.1",
                    port=args.port,
                    access_log=False,
                    log_level="warning",
                    timeout_graceful_shutdown=4,
                )
            )
            print(f"Open http://127.0.0.1:{args.port} · Ctrl+C to stop", flush=True)
            server.run()
        finally:
            supervisor.stop.set()
            thread.join(timeout=8)


if __name__ == "__main__":
    main()
