#!/usr/bin/env bash
# Deploy the Yuque and DuckDB extensions to an existing local Cognee Compose project.
set -euo pipefail

root=$(cd "$(dirname "$0")/.." && pwd)
compose=$(realpath "${COGNEE_COMPOSE:-$root/deployment/compose.yaml}")
upstream=$(realpath "${COGNEE_SOURCE:-$root/cognee}")
backend_base=${COGNEE_BACKEND_IMAGE:-cognee-yuque:1.0.27}
frontend_base=${COGNEE_FRONTEND_IMAGE:-cognee/cognee-ui:latest}
pinned=f63e43e4bc7df671ed3ca32a3dc4cdec616fb805
git -C "$upstream" cat-file -e "$pinned^{commit}"
test -f "$compose"
docker compose -f "$compose" config -q
docker image inspect "$backend_base" "$frontend_base" >/dev/null

# Build from the current extension code and the pinned upstream source.
build=$(mktemp -d)
trap 'rm -rf "$build"' EXIT
cd "$root"
uv sync --all-packages --locked --offline --python 3.12
uv build --package cognee-yuque-connector --wheel --offline --out-dir "$build/backend"
uv build --package cognee-duckdb-adapter --wheel --offline --out-dir "$build/backend"
target_platform=$(docker image inspect "$backend_base" --format '{{.Os}}/{{.Architecture}}')
if [[ "$target_platform" != linux/amd64 ]]; then
    echo "This deployment supports the WSL Linux/amd64 Cognee image; found $target_platform" >&2
    exit 1
fi
uv pip install --offline --link-mode copy --python 3.12 --python-platform x86_64-manylinux_2_28 --target "$build/backend/driver" "duckdb==2.0.0"
revision=$(cd "$build/backend"; sha256sum *.whl | sha256sum | cut -c1-16)
backend="cognee-extensions:deploy-$revision"
frontend="cognee-ui-extensions:deploy-$revision"
cat > "$build/backend/Dockerfile" <<'DOCKER'
ARG BACKEND_IMAGE=cognee-yuque:1.0.27
FROM ${BACKEND_IMAGE}
COPY *.whl /tmp/
COPY driver/ /app/.venv/lib/python3.12/site-packages/
RUN /app/.venv/bin/python -c "import duckdb; assert duckdb.__version__ == '2.0.0'" \
 && /usr/local/bin/pip --python /app/.venv install --no-index --no-deps /tmp/cognee_yuque_connector-*.whl /tmp/cognee_duckdb_adapter-*.whl \
 && /app/.venv/bin/python -m cognee_yuque_connector.install_backend /app \
 && /app/.venv/bin/python -m cognee_duckdb_adapter.install_backend /app \
 && printf '%s\n' 'from cognee_yuque_connector.asgi import app' 'from cognee_duckdb_adapter.host import install' 'install(app)' > /app/extensions_asgi.py \
 && grep -q 'cognee.api.client:app' /app/entrypoint.sh \
 && sed -i 's/cognee.api.client:app/extensions_asgi:app/g' /app/entrypoint.sh
DOCKER
docker build --pull=false --build-arg "BACKEND_IMAGE=$backend_base" -t "$backend" "$build/backend"

# The frontend is compiled in a fresh source tree. npm's cache may be reused.
git -C "$upstream" archive "$pinned" cognee-frontend | tar -x -C "$build"
uv run --no-sync python -m cognee_yuque_connector.install_frontend "$build/cognee-frontend"
uv run --no-sync python -m cognee_duckdb_adapter.install_frontend "$build/cognee-frontend"
uv run --no-sync python -m cognee_duckdb_adapter.install_search_frontend "$build/cognee-frontend"
(
    cd "$build/cognee-frontend"
    if [[ -z "${NEXT_FONT_GOOGLE_MOCKED_RESPONSES:-}" && -f "$(dirname "$compose")/fonts.cjs" ]]; then
        export NEXT_FONT_GOOGLE_MOCKED_RESPONSES="$(dirname "$compose")/fonts.cjs"
    fi
    npm ci --prefer-offline --no-audit --no-fund
    NEXT_TELEMETRY_DISABLED=1 npm run build -- --webpack
)
cat > "$build/cognee-frontend/Deploy.Dockerfile" <<'DOCKER'
ARG FRONTEND_IMAGE=cognee/cognee-ui:latest
FROM ${FRONTEND_IMAGE}
WORKDIR /app
USER root
RUN rm -rf .next public
COPY --chown=nextjs:nodejs .next/standalone/ ./
COPY --chown=nextjs:nodejs .next/static/ ./.next/static/
COPY --chown=nextjs:nodejs public/ ./public/
USER nextjs
DOCKER
cat > "$build/cognee-frontend/Deploy.Dockerfile.dockerignore" <<'IGNORE'
*
!.next
!.next/standalone
!.next/standalone/**
!.next/static
!.next/static/**
!public
!public/**
IGNORE
docker build --pull=false -f "$build/cognee-frontend/Deploy.Dockerfile" \
    --build-arg "FRONTEND_IMAGE=$frontend_base" -t "$frontend" "$build/cognee-frontend"

# Preserve the original project configuration and persist the deployed image pair.
override="$(dirname "$compose")/compose.deploy.yaml"
cat > "$build/compose.deploy.yaml" <<YAML
services:
  cognee:
    image: $backend
  frontend:
    image: $frontend
YAML
docker compose -f "$compose" -f "$build/compose.deploy.yaml" config -q
cp "$build/compose.deploy.yaml" "$override"
docker compose -f "$compose" -f "$override" up -d --pull never --wait cognee frontend
docker compose -f "$compose" -f "$override" ps
