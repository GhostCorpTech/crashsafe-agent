"""Failure containment in the process that owns every visitor's worker."""

import psycopg
import pytest

import crashsafe.runner as supervisor
from eval.harness import loopback_client, until
from tests.test_demo import API, connect, demo, finish, submit

__all__ = ["demo"]
pytestmark = pytest.mark.integration


def begin(client, variant, mode, fault=None):
    path = "/runs/" + submit(client, "/scenarios", variant=variant, mode=mode).json()["id"]
    if fault:
        submit(client, path + "/faults", fault=fault).raise_for_status()
    submit(client, path + "/start", example="partial").raise_for_status()
    return path


def test_one_broken_worker_does_not_stop_other_sessions(demo, monkeypatch):
    def exited(_process):
        raise RuntimeError("child_already_exited")

    monkeypatch.setattr(supervisor, "freeze_process", exited)
    _lab, url = demo
    with loopback_client(url) as broken, loopback_client(url) as healthy:
        connect(broken)
        connect(healthy)
        begin(broken, "full", "A", "freeze")
        assert finish(healthy, begin(healthy, "full", "A"))["run"]["status"] == "succeeded"
        assert finish(healthy, begin(healthy, "full", "B"))["run"]["status"] == "succeeded"
        for client in (broken, healthy):
            client.post(API + "/close", json={}).raise_for_status()


def test_kill_is_journaled_once_when_storage_fails_after_the_signal(demo, monkeypatch):
    original = supervisor.Runner.mark
    failures = []

    def flaky(self, run_id, kind, status, fence, **evidence):
        if status == "applied" and not failures:
            failures.append(run_id)
            raise psycopg.OperationalError("connection lost")
        return original(self, run_id, kind, status, fence, **evidence)

    monkeypatch.setattr(supervisor.Runner, "mark", flaky)
    _lab, url = demo
    with loopback_client(url) as client:
        connect(client)
        result = finish(client, begin(client, "full", "A", "kill"))
        applied = [
            e
            for e in result["events"]
            if e["kind"] == "fault" and e["details"]["state"] == "applied"
        ]
        assert failures
        assert result["run"]["status"] == "succeeded"
        assert [e["details"]["fence"] for e in applied] == [1]
        client.post(API + "/close", json={}).raise_for_status()


@pytest.mark.parametrize("variant", ["naive", "full"])
def test_cancelling_after_an_admitted_send_asks_for_review(demo, variant):
    _lab, url = demo
    with loopback_client(url) as client:
        connect(client)
        path = begin(client, variant, "C", "freeze")

        def frozen():
            run = client.get(API + path).json()["run"]
            return run["fault"]["status"] == "applied" and run

        assert until(frozen, 8)["refund_posts"] == 1
        submit(client, path + "/cancel").raise_for_status()
        assert client.get(API + path).json()["run"]["status"] == "needs_human"
        client.post(API + "/close", json={}).raise_for_status()
