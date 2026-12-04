import subprocess
import sys
from pathlib import Path


def test_incompatible_integrations_page_remains_unchanged(tmp_path):
    directory = tmp_path / "src/app/(app)/integrations"
    (directory / "partials").mkdir(parents=True)
    page = directory / "IntegrationsPage.tsx"
    original = (
        'import GoogleIntegrationsSection from "./partials/GoogleIntegrationsSection";\n'
        'import MoreDataSourcesSection from "./partials/MoreDataSourcesSection";\n'
        "export default function IntegrationsPage() { return null; }\n"
    )
    page.write_text(original)

    install = subprocess.run(
        [
            sys.executable,
            "-m",
            "cognee_yuque_connector.install_frontend",
            str(tmp_path),
        ],
        capture_output=True,
        check=False,
    )
    assert install.returncode != 0
    assert page.read_text() == original
    assert {p.relative_to(directory) for p in directory.rglob("*")} == {
        Path("IntegrationsPage.tsx"),
        Path("partials"),
    }
