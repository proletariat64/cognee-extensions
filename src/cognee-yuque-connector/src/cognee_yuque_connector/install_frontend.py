"""Add the Yuque card to a clean, pinned Cognee frontend build directory."""

import argparse
import shutil
import subprocess
from contextlib import ExitStack
from pathlib import Path
from tempfile import TemporaryDirectory

ASSETS = Path(__file__).with_name("assets")
CARD = Path("src/app/(app)/integrations/partials/YuqueIntegrationCard.tsx")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("frontend", type=Path)
    root = parser.parse_args().frontend.resolve()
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
    page = target.parent.parent / "IntegrationsPage.tsx"
    with TemporaryDirectory(dir=page.parent) as temp, ExitStack() as rollback:
        staged_page = Path(temp) / page.name
        subprocess.run([*patch, "-o", str(staged_page)], cwd=root, check=True)
        shutil.copymode(page, staged_page)
        with target.open("xb") as file:
            rollback.callback(target.unlink)
            file.write(card)
        staged_page.replace(page)
        rollback.pop_all()


if __name__ == "__main__":
    main()
