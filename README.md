# Cognee Extensions

[![CI](https://github.com/proletariat64/cognee-extensions/actions/workflows/ci.yml/badge.svg)](https://github.com/proletariat64/cognee-extensions/actions/workflows/ci.yml)

Licensed under the [MIT License](LICENSE).

Independent Python extensions for Cognee. The Yuque connector supports native
repository subscriptions, incremental synchronization, document-level filters,
and citations to the current published source. The OpenAI OAuth provider is
currently a package scaffold.

## Repository layout

| Path | Purpose |
| --- | --- |
| [src/cognee-yuque-connector](src/cognee-yuque-connector/README.md) | Yuque dataset connector |
| [src/cognee-llm-provider-openai](src/cognee-llm-provider-openai/README.md) | OpenAI OAuth LLM provider extension |
| [src/cognee-duckdb-adapter](src/cognee-duckdb-adapter/README.md) | DuckDB data adapter for Cognee |
| [docs](docs/README.md) | Architecture and development decisions |
| [scripts](scripts/README.md) | Development and release tooling |
| [tests](tests/README.md) | Shared workspace checks |

## Development

Use Python 3.12, uv, and Make. All packages share the root `.venv`.
Bootstrap uses the existing uv cache in offline mode and hardlinks cached
packages. Populate missing dependencies explicitly with
`uv sync --all-packages --python 3.12` before retrying bootstrap.

```sh
make bootstrap
make doc-guard
make test
make check
make release
make publish TARGET=cognee-yuque-connector
make deploy
```

Release builds local distributions in `dist/`. Publish requires a clean checkout
matching GitHub main, builds fresh artifacts, and creates a versioned GitHub Release
for the selected extension, using its package version and SHA-256 checksums. The
release tag is `<package>-v<version>`.
Keep deployment configuration, private source trees, and credentials outside
the public repository.

## Yuque connector

Run `make deploy` to build and install the extension in an existing local Cognee
Compose project and wait for both services to become healthy. See the
[connector setup and deployment guide](src/cognee-yuque-connector/README.md).

Connect Yuque in Integrations and select repositories. For a bounded subscription,
prepare a private TOML file with one entry per book:

```toml
[[subscriptions]]
id = "example"
book_id = "123"
include = ["456", "789"]
exclude = ["789"]
```

Import the file into the connected backend before selecting additional repositories
or refreshing existing ones. Include is applied first and exclude takes precedence.
An omitted or empty include admits every published document in that book. The
rules persist on the connection, and the next successful Refresh reconciles
removed documents. See the [document filter instructions](src/cognee-yuque-connector/README.md)
for the import command and the [acceptance procedure](src/cognee-yuque-connector/UAT.md).
