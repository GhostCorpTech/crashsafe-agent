import os

import pytest

from eval.harness import Lab


@pytest.fixture(scope="module")
def lab(gateway_dsn):
    agent = os.getenv("TEST_AGENT_DSN")
    if not agent:
        pytest.skip("set TEST_AGENT_DSN to an isolated real PostgreSQL database")
    with Lab(agent, gateway_dsn) as experiment:
        yield experiment


@pytest.mark.integration
def test_naive_replays_real_refund_after_connection_drops(lab):
    run = lab.seed("naive", "B")
    lab.arm(run["id"], "drop_after")
    at_end = lab.drive(run["id"])
    ledger = lab.witness(run["id"])
    refund_posts = [event for event in ledger["requests"] if event["kind"] == "refund"]
    assert lab.proxy_client.get(f"/control/worlds/{run['id']}").json()["applied"]
    assert at_end["status"] == "succeeded"
    assert len(refund_posts) == 2
    assert len(ledger["payments"]) == 2
    assert sum(row["payload"]["amount_minor"] for row in ledger["payments"]) == 480000
