"""Build and publish the current main commit to GitHub Releases."""

import hashlib
import subprocess
import tempfile
import tomllib
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
REPO = "proletariat64/cognee-extensions"


def run(*args: str) -> str:
    return subprocess.check_output(args, cwd=ROOT, text=True).strip()


def main() -> None:
    if run("git", "status", "--porcelain"):
        raise SystemExit("Publish requires a clean working tree")
    head = run("git", "rev-parse", "HEAD")
    remote = run(
        "git", "ls-remote", f"https://github.com/{REPO}.git", "refs/heads/main"
    )
    if remote.split()[0] != head:
        raise SystemExit("Publish requires HEAD to match GitHub main")

    names = ("cognee-yuque-connector", "cognee-llm-provider-openai")
    version = tomllib.loads((ROOT / "pyproject.toml").read_text())["project"]["version"]
    for name in names:
        metadata = tomllib.loads((ROOT / "src" / name / "pyproject.toml").read_text())
        if metadata["project"]["version"] != version:
            raise SystemExit(f"Version mismatch: {name}")

    with tempfile.TemporaryDirectory(prefix="cognee-release-") as temp:
        dist = Path(temp)
        subprocess.run(["make", "release", f"DIST_DIR={dist}"], cwd=ROOT, check=True)
        assets = []
        for name in names:
            stem = name.replace("-", "_") + "-" + version
            assets.extend([dist / f"{stem}-py3-none-any.whl", dist / f"{stem}.tar.gz"])
        for asset in assets:
            if not asset.is_file():
                raise SystemExit(f"Missing release artifact: {asset.name}")
        checksums = dist / "SHA256SUMS"
        checksums.write_text(
            "".join(
                f"{hashlib.file_digest(asset.open('rb'), 'sha256').hexdigest()}  {asset.name}\n"
                for asset in assets
            )
        )
        subprocess.run(
            [
                "gh",
                "release",
                "create",
                f"v{version}",
                "--repo",
                REPO,
                "--target",
                head,
                "--title",
                f"v{version}",
                "--generate-notes",
                *map(str, assets),
                str(checksums),
            ],
            cwd=ROOT,
            check=True,
        )


if __name__ == "__main__":
    main()
