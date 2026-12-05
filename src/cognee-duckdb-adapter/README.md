# Cognee DuckDB adapter

Connect local DuckDB databases in Cognee Integrations, select the tables or views
that belong in a Dataset, and inspect exact record and column counts. A saved
connection owns one native Dataset. Refresh statistics from that Dataset to see
the current source.

Use the workspace deployment target to install the extension alongside Yuque.
The supported deployment target is the local WSL Linux/amd64 Cognee image.
Deployment synchronizes the offline workspace cache and verifies the native
DuckDB driver inside the backend image.
In the private Cognee Compose configuration, mount source directories read-only
and set the backend environment variable `DUCKDB_SOURCE_ROOTS` to the paths
inside the container (colon-separated on Linux). The directories must be readable
by the Cognee user and contain the database files and any referenced Parquet data.
Preserve the absolute paths used by existing views or configure their source
paths for the deployed environment.

Only the local Cognee default owner may connect a source. Cognee reuses its
existing integration ownership and Dataset permissions. Each operation opens a
read-only database connection and releases it when finished. A missing file,
unreadable view or writer conflict appears with the affected source in the error.
Coordinate updates with the normal off-hours job.

The initial table metadata contract displays unknown update time when the source
does not expose an authoritative table timestamp.

Enable Cognee's native SQL tool calls with `TOOL_CALLS_ENABLED=true` on the
backend. In Search, choose a DuckDB Dataset and use Live SQL to ask questions
about the saved tables. Choose Knowledge graph for ordinary graph retrieval, Temporal graph for
explicit time-window retrieval, or Graph + SQL for both sources. When a document Dataset is selected, the Recall
mode also offers mixed retrieval using a connected DuckDB Dataset.

The native Recall tool connection name is `duckdb:<dataset UUID>`. The tools
scope uses that connection's current table selection and returns its executed
SQL, rows and errors. Decimal results are strings to preserve exact precision.

In a DuckDB Dataset, open Temporal graph, choose a saved relation and a
DATE or TIMESTAMP business-date column, then set the inclusive From and
Through dates. Build daily counts to materialize one fact per day through
Cognee DLT, including zero-count days. Saving the table selection creates
no graph facts.

Refresh daily counts to upsert the selected interval. The default maximum
interval is 3,660 inclusive days, configurable with `DUCKDB_MAX_TEMPORAL_DAYS`.
Deselecting a relation removes only that relation's materialized graph series;
a later build starts with the newly requested interval. Each metric series
uses the relation, business-date column and day as its logical identity.
A correction replaces the previous graph fact for that day and retains
materialized facts outside the requested interval. The graph status and
last graph import are shown separately from source table statistics.
Use the source statistics or Live SQL for current data outside the graph
refresh scope.

See the [deployed acceptance report](https://github.com/proletariat64/cognee-extensions/blob/main/docs/duckdb-acceptance.md) for
the tested browser, SQL, temporal retrieval, refresh and production scenarios.
