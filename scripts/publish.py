"""Build and publish the current main commit to GitHub Releases."""

import argparse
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
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("target", help="Workspace extension package name")
    target = parser.parse_args().target
    if run("git", "status", "--porcelain"):
        raise SystemExit("Publish requires a clean working tree")
    head = run("git", "rev-parse", "HEAD")
    remote = run(
        "git", "ls-remote", f"https://github.com/{REPO}.git", "refs/heads/main"
    )
    if remote.split()[0] != head:
        raise SystemExit("Publish requires HEAD to match GitHub main")

    workspace = tomllib.loads((ROOT / "pyproject.toml").read_text())
    members = workspace["tool"]["uv"]["workspace"]["members"]
    packages = {
        Path(member).name: ROOT / member / "pyproject.toml" for member in members
    }
    if target not in packages:
        raise SystemExit(f"Unknown extension: {target}")
    metadata = tomllib.loads(packages[target].read_text())["project"]
    version = metadata["version"]
    tag = f"{target}-v{version}"

    with tempfile.TemporaryDirectory(prefix="cognee-release-") as temp:
        dist = Path(temp)
        subprocess.run(["make", "release", f"DIST_DIR={dist}"], cwd=ROOT, check=True)
        stem = target.replace("-", "_") + "-" + version
        assets = [dist / f"{stem}-py3-none-any.whl", dist / f"{stem}.tar.gz"]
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
                tag,
                "--repo",
                REPO,
                "--target",
                head,
                "--title",
                f"{target} v{version}",
                "--generate-notes",
                *map(str, assets),
                str(checksums),
            ],
            cwd=ROOT,
            check=True,
        )


if __name__ == "__main__":
    main()
