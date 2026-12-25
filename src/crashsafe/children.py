import os
import signal
import subprocess
import sys
import sysconfig
from uuid import UUID

from crashsafe.db import ROOT


def child_environment(**values: str) -> dict:
    allowed = {"PATH", "SYSTEMROOT", "WINDIR", "TEMP", "TMP", "SYSTEMDRIVE", "LANG", "LC_ALL"}
    env = {key: value for key, value in os.environ.items() if key.upper() in allowed}
    env["PYTHONPATH"] = os.pathsep.join((str(ROOT / "src"), str(ROOT)))
    env["PYTHONUNBUFFERED"] = "1"
    return env | values


def spawn_worker(run_id: UUID, **env: str) -> subprocess.Popen:
    python = sys.executable
    environment = child_environment(**env)
    if os.name == "nt":
        # A venv's Windows launcher waits for a second interpreter process.
        # Keep the Popen handle on the process that actually owns the lease.
        python = sys._base_executable
        environment["PYTHONPATH"] += os.pathsep + sysconfig.get_path("purelib")
    return subprocess.Popen(
        [python, "-m", "crashsafe.worker", str(run_id)],
        cwd=ROOT,
        env=environment,
        stdin=subprocess.DEVNULL,
    )


def stop_process(proc: subprocess.Popen) -> None:
    if proc.poll() is None:
        proc.kill()
    proc.wait(timeout=5)


def process_signal(proc: subprocess.Popen, sig: signal.Signals) -> None:
    if proc.poll() is not None:
        raise RuntimeError("child_already_exited")
    if hasattr(os, "pidfd_open") and hasattr(signal, "pidfd_send_signal"):
        try:
            fd = os.pidfd_open(proc.pid)
        except OSError:
            proc.send_signal(sig)
        else:
            try:
                signal.pidfd_send_signal(fd, sig)
            finally:
                os.close(fd)
    else:
        proc.send_signal(sig)


def freeze_process(proc: subprocess.Popen) -> None:
    if proc.poll() is not None:
        raise RuntimeError("child_already_exited")
    if os.name == "nt":
        import psutil

        psutil.Process(proc.pid).suspend()
    else:
        process_signal(proc, signal.SIGSTOP)


def thaw_process(proc: subprocess.Popen) -> None:
    if proc.poll() is not None:
        return
    if os.name == "nt":
        import psutil

        psutil.Process(proc.pid).resume()
    else:
        process_signal(proc, signal.SIGCONT)


def is_frozen(pid: int) -> bool:
    if os.name == "nt":
        import psutil

        return psutil.Process(pid).status() == psutil.STATUS_STOPPED
    from pathlib import Path

    return any(
        line.startswith("State:\tT")
        for line in Path(f"/proc/{pid}/status").read_text().splitlines()
    )
