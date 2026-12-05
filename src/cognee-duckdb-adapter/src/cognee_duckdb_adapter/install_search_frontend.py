"""Expose native tool Recall in the pinned Cognee Search page."""

import argparse
from pathlib import Path


def install(root: Path) -> None:
    search = root / "src/app/(app)/search/SearchPage.tsx"
    recall = root / "src/modules/datasets/recallKnowledge.ts"
    edits = {
        recall: [
            ('  | "graph_context";', '  | "graph_context"\n  | "tools";'),
            (
                "  sessionId?: string;",
                "  sessionId?: string;\n  toolConnections?: string[];",
            ),
            (
                "  if (req.sessionId) body.session_id = req.sessionId;",
                "  if (req.sessionId) body.session_id = req.sessionId;\n  if (req.toolConnections) body.tool_connections = req.toolConnections;",
            ),
        ],
        search: [
            (
                "  const searchDatasetIds = effectiveDataset ? [effectiveDataset.id] : [];",
                """  const searchDatasetIds = effectiveDataset ? [effectiveDataset.id] : [];
  const duckdbDatasets = datasets.filter(dataset => dataset.name.startsWith("duckdb_"));
  const selectedDuckdb = effectiveDataset?.name.startsWith("duckdb_") ?? false;
  const [modeChoice, setModeChoice] = useState<{datasetId: string; mode: string}>();
  const recallMode = modeChoice?.datasetId === effectiveDataset?.id
    ? modeChoice?.mode ?? "graph" : selectedDuckdb ? "sql" : "graph";
  const sqlDataset = selectedDuckdb && recallMode !== "graph"
    ? effectiveDataset
    : duckdbDatasets.find(dataset => recallMode === "duckdb:" + dataset.id);
  const recallScope: "graph" | "tools" | ["graph", "tools"] =
    sqlDataset ? (recallMode === "sql" ? "tools" : ["graph", "tools"]) : "graph";""",
            ),
            (
                '{ query, scope: "graph", sessionId: convoId, datasetIds: searchDatasetIds },',
                '{ query, scope: recallScope, sessionId: convoId, datasetIds: searchDatasetIds, ...(sqlDataset ? {toolConnections: ["duckdb:" + sqlDataset.id]} : {}) },',
            ),
            (
                '                <BrainSelector allowAll={false} align="right" direction="up" />',
                """                <BrainSelector allowAll={false} align="right" direction="up" />
                {searchType === "text" && effectiveDataset && duckdbDatasets.length > 0 && (
                  <select aria-label="Recall mode" value={recallMode}
                    onChange={event => setModeChoice({datasetId: effectiveDataset.id, mode: event.target.value})}
                    className="rounded-lg border border-white/20 bg-transparent p-2 text-sm text-[var(--color-cognee-fg,#EDECEA)]">
                    <option value="graph">Knowledge graph</option>
                    {selectedDuckdb ? <>
                      <option value="sql">Live SQL</option>
                      <option value="both">Graph + SQL</option>
                    </> : duckdbDatasets.map(dataset => <option key={dataset.id} value={"duckdb:" + dataset.id}>Graph + SQL: {dataset.name}</option>)}
                  </select>
                )}""",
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
    for file, content in outputs.items():
        file.write_text(content)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("frontend", type=Path)
    install(parser.parse_args().frontend)
