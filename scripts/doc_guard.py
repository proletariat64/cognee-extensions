import re
from pathlib import Path

root = Path(__file__).resolve().parents[1]
readme = root / "README.md"
for link in re.findall(r"\[[^\]]+\]\(([^)]+)\)", readme.read_text()):
    if link.startswith(("https://", "http://")):
        continue
    if not (root / link).is_file():
        raise SystemExit(f"Missing README target: {link}")
for name in (
    "cognee-yuque-connector",
    "cognee-llm-provider-openai",
    "cognee-duckdb-adapter",
):
    if not (root / "src" / name / "pyproject.toml").is_file():
        raise SystemExit(f"Missing package: {name}")
print("Documentation layout verified")
