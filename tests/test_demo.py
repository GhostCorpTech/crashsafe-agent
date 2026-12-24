import os
from threading import Thread
from uuid import uuid4

import pytest

from crashsafe.api import create_api
from crashsafe.runner import Runner
from eval.harness import Lab, loopback_client, serve_app, until

pytestmark = pytest.mark.integration
API = "/api/v1"


@pytest.fixture(scope="module")
def demo(gateway_dsn):
    agent = os.getenv("TEST_AGENT_DSN")
    if not agent:
        pytest.skip("set TEST_AGENT_DSN")
    with Lab(agent, gateway_dsn) as lab, pytest.MonkeyPatch.context() as patch:
        for name, value in {
            "AGENT_DSN": agent,
            "GATEWAY_URL": lab.gateway_url,
            "PROXY_URL": lab.proxy_url,
            "OBSERVER_URL": lab.observer_url,
            "OBSERVER_TOKEN": lab.observer.headers["Authorization"].split()[1],
            "CONTROL_TOKEN": lab.gateway.headers["Authorization"].split()[1],
            "PROXY_CONTROL_TOKEN": lab.proxy_client.headers["Authorization"].split()[1],
            "DEMO_LIVE_ENABLED": "false",
            "DEMO_MAX_SESSIONS": "12",
        }.items():
            patch.setenv(name, value)
        runner = Runner()
        thread = Thread(target=runner.serve, daemon=True)
        thread.start()
        try:
            with serve_app(create_api()) as url:
                yield lab, url
        finally:
            runner.stop.set()
            thread.join(timeout=7)
            assert not thread.is_alive()


def connect(client):
    result = client.post(API + "/sessions", json={}).raise_for_status().json()
    client.headers["Authorization"] = "Bearer " + result["token"]
    return result["id"]


def submit(client, path, **options):
    return client.post(API + path, json={"command_id": str(uuid4()), **options})


def finish(client, path):
    def result():
        response = client.get(API + path).raise_for_status().json()
        return response if response["run"]["terminal"] else None

    return until(result, 18)


def test_guest_refund_loses_response_and_compares_in_a_fresh_world(demo):
    _lab, url = demo
    with loopback_client(url) as first, loopback_client(url) as other:
        connect(first)
        connect(other)
        body = {"command_id": str(uuid4()), "variant": "naive", "mode": "B"}
        created = first.post(API + "/scenarios", json=body).raise_for_status().json()
        assert first.post(API + "/scenarios", json=body).json() == created
        assert first.post(API + "/scenarios", json=body | {"mode": "C"}).status_code == 409
        path = "/runs/" + created["id"]
        assert other.get(API + path).status_code == 409
        assert other.get(API + path + "/ledger").status_code == 409
        assert submit(other, path + "/faults", fault="kill").status_code == 409
        assert (
            submit(first, path + "/start", text="refund 100 rub", consent=True).status_code == 403
        )
        submit(first, path + "/faults", fault="drop_after").raise_for_status()
        submit(first, path + "/start", example="damaged").raise_for_status()
        state = first.get(API + path).raise_for_status().json()["run"]
        assert state["status"] == "waiting_approval"
        original = {"plan_version": 1, "amount_minor": 240000}
        submit(first, path + "/approve", **original).raise_for_status()
        submit(first, path + "/plan", plan_version=1, amount_minor=225000).raise_for_status()
        assert submit(first, path + "/continue", plan_version=1).status_code == 409
        assert (
            submit(first, path + "/approve", plan_version=2, amount_minor=240000).status_code == 409
        )
        submit(first, path + "/approve", plan_version=2, amount_minor=225000).raise_for_status()
        submit(first, path + "/continue", plan_version=2).raise_for_status()
        a = finish(first, path)
        assert a["run"]["fault"]["status"] == "applied"
        assert a["run"]["returned_minor"] == 225000
        assert len(first.get(API + path + "/ledger").json()["payments"]) == 2
        clone = submit(first, path + "/compare", variant="full").raise_for_status().json()
        alt = "/runs/" + clone["id"]
        copy = first.get(API + alt).raise_for_status().json()["run"]
        assert copy["decision_id"] == a["run"]["decision_id"]
        assert not copy["approved"] and copy["amount_minor"] == 225000
        submit(
            first, alt + "/approve", plan_version=copy["plan_version"], amount_minor=225000
        ).raise_for_status()
        submit(first, alt + "/continue", plan_version=copy["plan_version"]).raise_for_status()
        b = finish(first, alt)
        assert b["run"]["status"] == "succeeded"
        assert b["run"]["recovery"] == "reconciled"
        assert b["run"]["decision_source"] == "reused"
        assert len(first.get(API + alt + "/ledger").json()["payments"]) == 1
        assert len(first.get(API + path + "/ledger").json()["payments"]) == 2
        cursor = b["events"][-2]["seq"]
        response = first.get(API + alt + "/events", headers={"Last-Event-ID": str(cursor)})
        assert f"id: {cursor + 1}" in response.text
        assert "world_token" not in response.text
        for client in (first, other):
            client.post(API + "/close", json={}).raise_for_status()


@pytest.mark.parametrize("kind", ["kill", "freeze"])
def test_supervisor_targets_the_owning_child_only(demo, kind):
    _lab, url = demo
    with loopback_client(url) as client:
        connect(client)
        path = "/runs/" + submit(client, "/scenarios", variant="full", mode="A").json()["id"]
        submit(client, path + "/faults", fault=kind).raise_for_status()
        submit(client, path + "/start", example="partial").raise_for_status()
        completed = finish(client, path)
        assert completed["run"]["fence"] >= 2
        assert completed["run"]["fault"]["status"] == "applied"
        assert completed["run"]["status"] == "succeeded"
        assert len(client.get(API + path + "/ledger").json()["payments"]) == 1
        client.post(API + "/close", json={}).raise_for_status()


def test_key_free_decisions_and_expired_visibility(demo):
    lab, url = demo
    with loopback_client(url) as client:
        sid = connect(client)
        for example, expected in [("duplicate", "rejected"), ("details", "need_info")]:
            path = "/runs/" + submit(client, "/scenarios", variant="full", mode="C").json()["id"]
            submit(client, path + "/start", example=example).raise_for_status()
            assert finish(client, path)["run"]["status"] == expected
            assert client.get(API + path + "/ledger").json()["payments"] == []
        with lab.db.transaction() as conn:
            conn.execute("UPDATE sessions SET present_until=clock_timestamp() WHERE id=%s", (sid,))
        assert client.get(API + path).status_code == 401

        def purged():
            with lab.db.transaction() as conn:
                return not conn.execute("SELECT id FROM sessions WHERE id=%s", (sid,)).fetchone()

        until(purged, 6)
