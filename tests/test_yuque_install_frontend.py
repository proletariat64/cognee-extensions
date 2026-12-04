import os
import subprocess
import sys
from pathlib import Path

import pytest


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


@pytest.mark.skipif(os.geteuid() == 0, reason="requires ordinary permission checks")
def test_unwritable_card_directory_preserves_page_and_retry_succeeds(tmp_path):
    directory = tmp_path / "src/app/(app)/integrations"
    partials = directory / "partials"
    partials.mkdir(parents=True)
    page = directory / "IntegrationsPage.tsx"
    page.write_text(
        'import GoogleIntegrationsSection from "./partials/GoogleIntegrationsSection";\n'
        'import MoreDataSourcesSection from "./partials/MoreDataSourcesSection";\n'
        '            <h2 style={{ fontSize: 18, fontWeight: 700, color: "#EDECEA", margin: "0 0 4px", letterSpacing: "-0.01em" }}>Data sources</h2>\n'
        '            <p style={{ fontSize: 14, color: "rgba(237,236,234,0.55)", margin: 0 }}>Connect your Google account to turn Drive and Gmail into searchable memory.</p>\n'
        "          </div>\n"
        "          <div>\n"
        "            <GoogleIntegrationsSection />\n"
        "          </div>\n"
    )
    page.chmod(0o640)
    original = page.read_bytes()
    command = [
        sys.executable,
        "-m",
        "cognee_yuque_connector.install_frontend",
        str(tmp_path),
    ]
    partials.chmod(0o555)
    try:
        result = subprocess.run(command, capture_output=True, check=False)
        assert result.returncode != 0
        assert b"Permission denied" in result.stderr
        assert page.read_bytes() == original
        assert list(partials.iterdir()) == []
    finally:
        partials.chmod(0o755)
    subprocess.run(command, check=True)
    assert "<YuqueIntegrationCard />" in page.read_text()
    assert (partials / "YuqueIntegrationCard.tsx").is_file()
    assert page.stat().st_mode & 0o777 == 0o640
