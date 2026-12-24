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


@pytest.mark.integration
@pytest.mark.parametrize(
    ("variant", "mode", "count", "status"),
    [
        ("checkpoint", "A", 1, "succeeded"),
        ("checkpoint", "B", 2, "succeeded"),
        ("full", "A", 1, "succeeded"),
        ("full", "B", 1, "succeeded"),
        ("full", "C", 1, "needs_human"),
    ],
)
def test_post_commit_loss_is_resolved_under_gateway_contract(lab, variant, mode, count, status):
    # Keep B's first search empty even on a host with slow process startup.
    run = lab.seed(variant, mode, visibility_ms=30_000 if variant == "checkpoint" else 1200)
    lab.arm(run["id"], "drop_after")
    finished = lab.drive(run["id"])
    ledger = lab.witness(run["id"])
    assert len(ledger["payments"]) == count
    assert finished["status"] == status
    assert len(ledger["crm"]) == len(ledger["mail"]) == (status == "succeeded")
    if variant == "full" and mode == "B":
        outcomes = [req["outcome"] for req in ledger["requests"] if req["kind"] == "lookup"]
        assert outcomes[0] == "empty" and outcomes[-1] == "found"
    if variant == "full" and mode == "C":
        assert finished["reserved_minor"] == 240000
        assert finished["refund_receipt"] is None


@pytest.mark.integration
@pytest.mark.parametrize("mode", ["B", "C"])
def test_dropped_before_delivery_requires_manual_review(lab, mode):
    run = lab.seed("full", mode)
    lab.arm(run["id"], "drop_before")
    final = lab.drive(run["id"], RECONCILE_MS="650")
    assert final["status"] == "needs_human"
    assert final["refund_posts"] == 1
    assert lab.witness(run["id"])["payments"] == []
