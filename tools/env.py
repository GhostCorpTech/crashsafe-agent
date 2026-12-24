import os
from pathlib import Path
from secrets import token_urlsafe

ROOT = Path(__file__).resolve().parents[1]
FIELDS = (
    "CLUSTER_PASSWORD",
    "AGENT_PASSWORD",
    "GATEWAY_PASSWORD",
    "OBSERVER_PASSWORD",
    "CONTROL_TOKEN",
    "OBSERVER_TOKEN",
    "PROXY_CONTROL_TOKEN",
)


def main():
    target = ROOT / ".env"
    if target.exists():
        print("Using existing project settings.")
        return
    contents = (ROOT / ".env.example").read_text(encoding="utf-8")
    settings = "".join(f"{key}={token_urlsafe(36)}\n" for key in FIELDS)
    with os.fdopen(
        os.open(target, os.O_CREAT | os.O_WRONLY | os.O_EXCL, 0o600),
        "w",
        encoding="utf-8",
        newline="\n",
    ) as handle:
        handle.write(settings + contents)
    print("Created private settings. Local recorded cases are ready.")


if __name__ == "__main__":
    main()
