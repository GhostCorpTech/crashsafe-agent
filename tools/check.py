"""Recompute every published number offline. Needs no API key, database or Docker."""

import sys
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from eval import pilot, report  # noqa: E402
from tools import evidence  # noqa: E402


def main():
    for module in (report, pilot, evidence):
        with patch.object(sys, "argv", [module.__name__, "--check"]):
            module.main()
        print(f"{module.__name__}: ok")


if __name__ == "__main__":
    main()
