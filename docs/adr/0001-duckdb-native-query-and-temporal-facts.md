# ADR 0001: Native DuckDB query and temporal facts

Status: Accepted

## Context

A personal Temporal Knowledge Base needs exact operational results, and it
needs selected historical facts alongside documents. Local DuckDB files and
their Parquet-backed views remain authoritative. The operator coordinates
source writes through the existing off-hours update process.

## Decision

An independently packaged adapter opens the source using the official
DuckDB Python API for each read operation. Integrations persists one
connection per source file using Cognee's existing credential ownership
mechanism, with one associated native Dataset. Selected relations use distinct
identifiers for each schema and table pair. The extension resolves the saved
connection and Dataset ownership on every live query or explicit graph build.

Cognee's native Text-to-SQL generation and result flow handles live Recall.
The adapter exposes the selected relation schema and executes bounded
read-only queries. The native DLT path materializes only an explicitly
requested daily-count series. Relation, event column and period identify the
logical fact; refreshing a bounded interval reconciles its values while
preserving facts outside that interval. Removing a selected relation retracts
its native DLT manifest and derived graph facts. A reselected relation starts
with the explicitly requested interval. Import Time describes when the graph
was refreshed; Event Time describes the period represented by each fact.

Save the native connection before creating its Dataset. If creation fails,
the incomplete connection is excluded from the active Dataset inventory and
the operator can retry. Normal Datasets remain available through Cognee's
ordinary UI.

## Consequences

Live queries read committed source data; graph retrieval reads materialized
historical facts and reports graph readiness separately from source metadata.
The source remains read-only inside Docker. File locks and source failures
surface through the normal request path. Full-table graph materialization,
database writes and distributed coordination are outside the initial scope.
