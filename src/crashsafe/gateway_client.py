from dataclasses import dataclass
from uuid import UUID

import httpx


@dataclass(frozen=True)
class Result:
    kind: str
    receipt: dict | None = None
    reason: str = ""


def exact(receipt: dict, expected: dict) -> bool:
    if not isinstance(receipt, dict):
        return False
    try:
        UUID(receipt["receipt_id"])
    except (KeyError, ValueError, TypeError, AttributeError):
        return False
    return {k: v for k, v in receipt.items() if k != "receipt_id"} == expected


class GatewayClient:
    def __init__(self, url: str, run_id: UUID, token: str, timeout: float, *, fence: int):
        self.client = httpx.Client(
            base_url=f"{url.rstrip('/')}/work/{run_id}/",
            headers={"Authorization": f"Bearer {token}", "X-Worker-Fence": str(fence)},
            timeout=timeout,
            trust_env=False,
            follow_redirects=False,
        )

    def close(self) -> None:
        self.client.close()

    def send(
        self, path: str, payload: dict, *, key: str | None = None, put: bool = False
    ) -> Result:
        try:
            response = self.client.request(
                "PUT" if put else "POST",
                path,
                json=payload,
                headers={"Idempotency-Key": key} if key else {},
            )
            if response.status_code == 409:
                return Result("unsafe", reason="provider_conflict")
            if response.status_code in (400, 410, 422):
                return Result("refused", reason=f"http_{response.status_code}")
            if response.status_code != 200:
                return Result("unknown", reason=f"http_{response.status_code}")
            receipt = response.json()
        except (httpx.HTTPError, ValueError):
            return Result("unknown", reason="response_missing")
        if not exact(receipt, payload):
            return Result("unsafe", reason="receipt_mismatch")
        return Result("confirmed", receipt)

    def lookup(self, payload: dict) -> Result:
        try:
            response = self.client.get("refunds", params={"merchant_ref": payload["merchant_ref"]})
            response.raise_for_status()
            matches = response.json()["matches"]
        except (httpx.HTTPError, ValueError, KeyError, TypeError):
            return Result("unknown", reason="lookup_unavailable")
        if matches == []:
            return Result("empty", reason="lookup_empty")
        if not isinstance(matches, list) or len(matches) != 1 or not exact(matches[0], payload):
            return Result("unsafe", reason="lookup_conflict")
        return Result("confirmed", matches[0])
