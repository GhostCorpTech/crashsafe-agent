from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, datetime, timedelta
from uuid import uuid4

import pytest
from fastapi.testclient import TestClient

from crashsafe.db import Database
from services.gateway.app import gateway, observer

pytestmark = pytest.mark.integration
CONTROL = {"Authorization": "Bearer testing-controller"}
OBSERVER = {"Authorization": "Bearer testing-observer"}
WORK = {"Authorization": "Bearer synthetic-worker-token-for-tests"}


@pytest.fixture
def lab(gateway_dsn):
    with (
        TestClient(gateway(gateway_dsn, "testing-controller")) as work,
        TestClient(observer(gateway_dsn, "testing-observer")) as witness,
    ):
        yield work, witness


def create(work, mode, visibility_ms=0):
    world = uuid4()
    response = work.put(
        f"/control/worlds/{world}",
        headers=CONTROL,
        json={
            "mode": mode,
            "worker_token": "synthetic-worker-token-for-tests",
            "visibility_ms": visibility_ms,
            "expires_at": (datetime.now(UTC) + timedelta(minutes=5)).isoformat(),
        },
    )
    response.raise_for_status()
    payload = {
        "order_id": str(uuid4()),
        "amount_minor": 240000,
        "currency": "RUB",
        "merchant_ref": "case-1",
        "recipient": "example",
    }
    return world, payload


def test_a_serializes_concurrent_keys_and_rejects_parameter_change(lab):
    work, witness = lab
    world, payload = create(work, "A")
    url = f"/work/{world}/refunds"
    headers = WORK | {"Idempotency-Key": "steady"}

    def send(_index):
        res = work.post(url, json=payload, headers=headers)
        return res.raise_for_status().json()["receipt_id"]

    with ThreadPoolExecutor(8) as pool:
        ids = list(pool.map(send, range(16)))
    assert len(set(ids)) == 1
    assert (
        work.post(url, json=payload | {"amount_minor": 299900}, headers=headers).status_code == 409
    )
    ledger = witness.get(f"/observe/{world}", headers=OBSERVER).raise_for_status().json()
    assert len(ledger["payments"]) == 1
    assert len(ledger["requests"]) == 17


@pytest.mark.parametrize("mode", ["B", "C"])
def test_modes_b_and_c_really_accept_duplicate_posts(lab, gateway_dsn, mode):
    work, witness = lab
    world, payload = create(work, mode, visibility_ms=60_000)
    url = f"/work/{world}/refunds"
    headers = WORK | {"Idempotency-Key": "does-not-protect-this-mode"}
    assert work.post(url, json=payload, headers=headers).status_code == 200
    assert work.post(url, json=payload, headers=headers).status_code == 200
    assert len(witness.get(f"/observe/{world}", headers=OBSERVER).json()["payments"]) == 2

    def search():
        return work.get(url, params={"merchant_ref": "case-1"}, headers=WORK)

    if mode == "C":
        assert search().status_code == 405
    else:
        assert search().json() == {"matches": []}
        db = Database(gateway_dsn)
        try:
            with db.transaction() as conn:
                conn.execute(
                    "UPDATE payments SET visible_at = clock_timestamp() WHERE world_id = %s",
                    (world,),
                )
        finally:
            db.close()
        assert len(search().json()["matches"]) == 2


def test_world_permissions_and_close(lab):
    work, witness = lab
    world, payload = create(work, "C")
    path = f"/work/{world}/refunds"
    assert work.post(path, headers=CONTROL, json=payload).status_code == 404
    assert witness.get(f"/observe/{world}", headers=WORK).status_code == 401
    assert work.get(f"/observe/{world}", headers=WORK).status_code == 404
    assert work.delete(f"/control/worlds/{world}", headers=CONTROL).status_code == 409
    work.post(f"/control/worlds/{world}/close", headers=CONTROL).raise_for_status()
    assert work.post(path, headers=WORK, json=payload).status_code == 410
    work.delete(f"/control/worlds/{world}", headers=CONTROL).raise_for_status()
    assert work.post(path, headers=WORK, json=payload).status_code == 404
