# Cognee DuckDB adapter

Connect local DuckDB databases in Cognee Integrations, select the tables or views
that belong in a Dataset, and inspect exact record and column counts. A saved
connection owns one native Dataset. Refresh statistics from that Dataset to see
the current source.

Use the workspace deployment target to install the extension alongside Yuque.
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
