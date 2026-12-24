import shutil
import socket
import subprocess
from pathlib import Path

import psycopg

from eval.harness import until


def free_port():
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        return sock.getsockname()[1]


class Postgres:
    """An evaluation-owned cluster. Restart operations never accept an external data directory."""

    def __init__(self, base: Path, label: str, pg_bin: Path | None):
        self.path = (base / label).resolve()
        self.path.mkdir()
        self.data = self.path / "data"
        self.port = free_port()
        self.dsn = f"postgresql://postgres@127.0.0.1:{self.port}/postgres?connect_timeout=1"
        self.pg_bin = pg_bin
        self.proc = None

    def binary(self, name):
        result = shutil.which(str(self.pg_bin / name)) if self.pg_bin else shutil.which(name)
        if not result:
            raise RuntimeError(f"PostgreSQL 18 binary {name} is unavailable. Set --pg-bin.")
        return result

    def __enter__(self):
        log = self.path / "init.log"
        with log.open("wb") as fd:
            p = subprocess.run(
                [
                    self.binary("initdb"),
                    "-D",
                    str(self.data),
                    "-U",
                    "postgres",
                    "-A",
                    "trust",
                    "-E",
                    "UTF8",
                    "--locale=C",
                ],
                stdout=fd,
                stderr=subprocess.STDOUT,
                timeout=60,
                check=False,
            )
        if p.returncode:
            raise RuntimeError(f"initdb failed. See {log}")
        self.start()
        return self

    def alive(self):
        if self.proc.poll() is not None:
            raise RuntimeError(f"Postgres exited. See {self.path / 'postgres.log'}")
        try:
            with psycopg.connect(self.dsn) as conn:
                return conn.execute("SELECT pg_postmaster_start_time()").fetchone()[0]
        except psycopg.OperationalError:
            return None

    def start(self):
        with (self.path / "postgres.log").open("ab") as log:
            self.proc = subprocess.Popen(
                [
                    self.binary("postgres"),
                    "-D",
                    str(self.data),
                    "-h",
                    "127.0.0.1",
                    "-p",
                    str(self.port),
                    "-c",
                    "max_connections=60",
                    "-c",
                    "shared_buffers=32MB",
                    "-c",
                    "fsync=on",
                    "-c",
                    "synchronous_commit=on",
                ],
                stdout=log,
                stderr=subprocess.STDOUT,
                stdin=subprocess.DEVNULL,
            )
        try:
            return until(self.alive, 12)
        except BaseException:
            self.stop()
            raise

    def stop(self):
        if self.proc is None or self.proc.poll() is not None:
            return
        subprocess.run(
            [
                self.binary("pg_ctl"),
                "-D",
                str(self.data),
                "-w",
                "-t",
                "8",
                "-m",
                "immediate",
                "stop",
            ],
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
            timeout=12,
            check=False,
        )
        if self.proc.poll() is None:
            self.proc.kill()
        self.proc.wait(timeout=8)

    def restart(self):
        first = self.alive()
        first_pid = self.proc.pid
        self.stop()
        second = self.start()
        if first == second:
            raise RuntimeError("postgres_instance_did_not_change")
        return {
            "old_pid": first_pid,
            "new_pid": self.proc.pid,
            "old_start": first.isoformat(),
            "new_start": second.isoformat(),
        }

    def __exit__(self, *_exc):
        self.stop()
