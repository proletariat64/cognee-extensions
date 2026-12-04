"""Add the Yuque card to a clean, pinned Cognee frontend build directory."""

import argparse
import subprocess
from pathlib import Path

ASSETS = Path(__file__).with_name("assets")
CARD = Path("src/app/(app)/integrations/partials/YuqueIntegrationCard.tsx")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("frontend", type=Path)
    root = parser.parse_args().frontend
    target = root / CARD
    if target.exists():
        parser.error("Start with a fresh Cognee frontend build directory.")
    subprocess.run(
        [
            "patch",
            "--batch",
            "--forward",
            "-p1",
            "-i",
            str(ASSETS / "integrations.patch"),
        ],
        cwd=root,
        check=True,
    )
    target.write_bytes((ASSETS / CARD.name).read_bytes())


if __name__ == "__main__":
    main()
