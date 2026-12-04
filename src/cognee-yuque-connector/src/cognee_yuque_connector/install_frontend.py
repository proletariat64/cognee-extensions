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
    if not target.parent.is_dir():
        parser.error("The Cognee frontend integration components directory is missing.")
    if target.exists():
        parser.error("Start with a fresh Cognee frontend build directory.")
    card = (ASSETS / CARD.name).read_bytes()
    patch = [
        "patch",
        "--batch",
        "--forward",
        "--fuzz=0",
        "-p1",
        "-i",
        str(ASSETS / "integrations.patch"),
    ]
    subprocess.run([*patch, "--dry-run"], cwd=root, check=True)
    subprocess.run(patch, cwd=root, check=True)
    target.write_bytes(card)


if __name__ == "__main__":
    main()
