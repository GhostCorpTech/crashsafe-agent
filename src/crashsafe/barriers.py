import os
from collections.abc import Callable
from uuid import UUID

import httpx

Barrier = Callable[[str, UUID, int], None]


def no_barrier(_point: str, _run_id: UUID, _fence: int) -> None:
    pass


def barrier_from_env() -> Barrier:
    url = os.getenv("BARRIER_URL")
    if not url:
        return no_barrier
    token = os.environ["BARRIER_TOKEN"]

    def arrive(point: str, run_id: UUID, fence: int) -> None:
        with httpx.Client(timeout=40.0, trust_env=False) as client:
            response = client.post(
                url,
                json={"point": point, "run_id": str(run_id), "fence": fence, "pid": os.getpid()},
                headers={"Authorization": f"Bearer {token}"},
            )
            response.raise_for_status()

    return arrive
