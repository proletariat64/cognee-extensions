"""Apply the Yuque citation presentation to a fresh, pinned Cognee backend tree."""

import argparse
import subprocess
from pathlib import Path


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "root", type=Path, help="Directory containing the cognee package"
    )
    root = parser.parse_args().root
    patch = Path(__file__).with_name("assets") / "citations.patch"
    command = ["patch", "-p1", "--fuzz=0", "--batch", "--forward", "-i", str(patch)]
    subprocess.run([*command, "--dry-run"], cwd=root, check=True)
    subprocess.run(command, cwd=root, check=True)


if __name__ == "__main__":
    main()
