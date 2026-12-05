"""Install the DuckDB extension into a fresh pinned Cognee frontend tree."""

import argparse
from pathlib import Path

ASSETS = Path(__file__).with_name("assets")


def install(root: Path) -> None:
    app = root / "src/app/(app)"
    page = app / "integrations/IntegrationsPage.tsx"
    finder = app / "datasets/DatasetsPage.tsx"
    detail = app / "datasets/[id]/page.tsx"
    target = app / "integrations/partials/DuckdbSource.tsx"
    edits = {
        page: [
            (
                'import GoogleIntegrationsSection from "./partials/GoogleIntegrationsSection";',
                'import GoogleIntegrationsSection from "./partials/GoogleIntegrationsSection";\nimport DuckdbIntegrationCard from "./partials/DuckdbSource";',
            ),
            (
                "<GoogleIntegrationsSection />",
                "<GoogleIntegrationsSection />\n            <DuckdbIntegrationCard />",
            ),
        ],
        finder: [
            (
                'import DocumentsPanel from "./partials/DocumentsPanel";',
                'import DocumentsPanel from "./partials/DocumentsPanel";\nimport { DuckdbDatasetPanel } from "../integrations/partials/DuckdbSource";',
            ),
            (
                "          <DocumentsPanel\n",
                '          {selectedId && selectedDataset?.name.startsWith("duckdb_") ? <DuckdbDatasetPanel key={selectedId} datasetId={selectedId} fallback={null} /> : <DocumentsPanel\n',
            ),
            (
                "            onRetryDocs={retryDocs}\n          />",
                "            onRetryDocs={retryDocs}\n          />}",
            ),
        ],
        detail: [
            (
                'import DatasetDetailPage from "./DatasetDetailPage";',
                'import DatasetDetailPage from "./DatasetDetailPage";\nimport { DuckdbDatasetPanel } from "../../integrations/partials/DuckdbSource";',
            ),
            (
                "return <DatasetDetailPage datasetId={id} />;",
                "return <DuckdbDatasetPanel key={id} datasetId={id} fallback={<DatasetDetailPage datasetId={id} />} />;",
            ),
        ],
    }
    outputs = {}
    for file, replacements in edits.items():
        content = file.read_text()
        for old, new in replacements:
            if content.count(old) != 1:
                raise ValueError(f"Unsupported Cognee frontend: {file}")
            content = content.replace(old, new)
        outputs[file] = content
    for name in ("DuckdbSource.tsx", "DuckdbApi.ts", "DuckdbTemporal.tsx"):
        with target.with_name(name).open("x") as file:
            file.write((ASSETS / name).read_text())
    for file, content in outputs.items():
        file.write_text(content)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("frontend", type=Path)
    install(parser.parse_args().frontend)
