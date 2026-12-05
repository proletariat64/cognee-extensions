import tomllib
from importlib.metadata import version
from pathlib import Path


def test_extension_packages_installed():
    root = Path(__file__).resolve().parents[1]
    workspace = tomllib.loads((root / "pyproject.toml").read_text())
    for member in workspace["tool"]["uv"]["workspace"]["members"]:
        project = tomllib.loads((root / member / "pyproject.toml").read_text())[
            "project"
        ]
        assert version(project["name"]) == project["version"]
