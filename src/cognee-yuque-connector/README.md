# Cognee Yuque connector

Connect Yuque from **Integrations** in a personal Cognee deployment. The backend uses its installed Yuque CLI and stores the connection and repository selection with Cognee. Authorize the CLI under the backend service account with `yuque --force whoami`.

## Backend

The host target is Cognee 1.6.11 at upstream commit `f63e43e4bc7df671ed3ca32a3dc4cdec616fb805` and Yuque CLI 1.0.27. Build the wheel with `make release` at the workspace root. In a derived backend image, install this wheel into Cognee's own environment, then point the existing ASGI command to `cognee_yuque_connector.asgi:app`. For the pinned Docker host these image steps preserve the upstream startup and migration flow:

```dockerfile
ARG BACKEND_IMAGE
FROM ${BACKEND_IMAGE}
COPY cognee_yuque_connector-*.whl /tmp/
RUN /usr/local/bin/pip --python /app/.venv install --no-deps --no-index /tmp/cognee_yuque_connector-*.whl \
 && /app/.venv/bin/python -m cognee_yuque_connector.install_backend /app \
 && grep -q 'cognee.api.client:app' /app/entrypoint.sh \
 && sed -i 's/cognee.api.client:app/cognee_yuque_connector.asgi:app/g' /app/entrypoint.sh
```

Use a backend base image with the CLI installed. Maintain the existing persisted CLI authorization and Cognee storage mounts. Supply Cognee's normal persisted integration-credential keyring (`INTEGRATION_CREDENTIALS_KEYS` or `INTEGRATION_CREDENTIALS_KEY`). The CLI retains its own credentials. In personal, optional-authentication mode the default Cognee user owns the CLI. In authenticated deployments set `YUQUE_COGNEE_OWNER_ID` to the Cognee user UUID authorized to use that server-side session.

Complete CLI account changes between sync runs. Refresh checks the active account before reading, after discovery and before committing extracted rows.

## Frontend

Install the wheel into a build environment and obtain the matching upstream `cognee-frontend` directory in a fresh build checkout. Apply the integration during the source build:

```sh
python -m cognee_yuque_connector.install_frontend ./cognee-frontend
docker build -t cognee-ui-yuque ./cognee-frontend
```

Run the resulting frontend with its existing backend URL. Open **Integrations → Yuque**, connect, and save selected knowledge repositories. Editing a selection starts Cognee's native sync workflow. **Refresh** runs it again on demand. **Disconnect** releases the Cognee connection and retains the CLI session and existing dataset.

Refresh inventories every selected repository before ingestion. Each published document keeps its Yuque ID, title and URL. Refresh compares its publication time, title and source URL with the last successfully staged inventory. Unchanged documents reuse their staged bodies; edits load Markdown again and replace the previous representation under the same source ID. Cognee builds the dataset through its native remember workflow using the configured model limits. The backend build step renders selected Yuque evidence as clickable source links in normal RAG and hybrid answers.

After a complete inventory, Cognee forgets documents that have left the selected repositories. An incomplete listing marks Refresh as failed and preserves the prior knowledge. Retry Refresh once the source is available. Saving an empty selection withdraws all imported Yuque documents from that connection.

## Document filters

A connection can narrow each selected repository to chosen documents. Rules are imported from a TOML file of `[[subscriptions]]` entries keyed by `book_id`, each with optional `include` and `exclude` arrays of document ID strings:

```toml
[[subscriptions]]
id = "yuque-main"
book_id = "340695"
include = ["489573877", "536189228"]
exclude = ["536189228"]
```

Import inside the backend container after connecting Yuque in **Integrations**:

```sh
docker cp subscriptions.toml <cognee-container>:/tmp/subscriptions.toml
docker exec <cognee-container> /app/.venv/bin/python \
    -m cognee_yuque_connector.import_subscriptions /tmp/subscriptions.toml
```

The import applies to the books it lists and preserves rules stored by earlier imports for other books. An entry with empty `include` and `exclude` restores that book to all published documents. Entries of another `type` are skipped.

On Refresh, include is applied first to published documents and an empty or omitted include admits all of them; then exclude subtracts, so a document in both lists is excluded. Filtering happens while building the inventory, before document bodies are fetched and before any model call. Rules are stored with the connection, survive restarts, stay independent per book, and are retained when the repository selection changes through the book picker. Documents that leave scope are forgotten by the next successful Refresh; an incomplete discovery preserves existing knowledge.

Run the [deployed connector acceptance procedure](UAT.md) with a dedicated test repository.


## Local deployment

Run `make deploy` from the workspace root. The command builds the current Yuque wheel and the pinned upstream frontend, installs the integration into derived images, then updates the existing Compose project and waits for healthy services.

Defaults are `deployment/compose.yaml` and `cognee/` in the workspace. Set `COGNEE_COMPOSE` and `COGNEE_SOURCE` to absolute paths for a separate worktree. Set `COGNEE_BACKEND_IMAGE` and `COGNEE_FRONTEND_IMAGE` to select existing compatible base images. The build uses local Node.js, npm, uv and Docker. For offline font builds, place the local Next.js font response cache at `fonts.cjs` beside the Compose file, or set `NEXT_FONT_GOOGLE_MOCKED_RESPONSES`.

The Compose file must define `cognee` and `frontend` services with their existing persistence, authentication, health checks and ports. The command writes the deployed image pair to `compose.deploy.yaml` beside the Compose file. For later manual Compose operations include both files:

```sh
docker compose -f deployment/compose.yaml -f deployment/compose.deploy.yaml ps
```
