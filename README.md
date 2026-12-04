# Cognee Extensions

[![CI](https://github.com/proletariat64/cognee-extensions/actions/workflows/ci.yml/badge.svg)](https://github.com/proletariat64/cognee-extensions/actions/workflows/ci.yml)

Licensed under the [MIT License](LICENSE).

Independent Python extensions for Cognee. This repository is at the initial
scaffolding stage.

## Repository layout

| Path | Purpose |
| --- | --- |
| [src/cognee-yuque-connector](src/cognee-yuque-connector/README.md) | Yuque dataset connector |
| [src/cognee-llm-provider-openai](src/cognee-llm-provider-openai/README.md) | OpenAI OAuth LLM provider extension |
| [docs](docs/README.md) | Architecture and development decisions |
| [scripts](scripts/README.md) | Development and release tooling |
| [tests](tests/README.md) | Shared workspace checks |

## Development

Use Python 3.12, uv, and Make. Both packages share the root `.venv`.
Bootstrap uses the existing uv cache in offline mode and hardlinks cached
packages. Populate missing dependencies explicitly with
`uv sync --all-packages --python 3.12` before retrying bootstrap.

```sh
make bootstrap
make doc-guard
make test
make check
make release
make publish
make deploy
```

Release builds local distributions in `dist/`. Publish requires a clean checkout
matching GitHub main, builds fresh artifacts, and creates a versioned GitHub Release
with both packages and SHA-256 checksums.
Keep deployment configuration, private source trees, and credentials outside
the public repository.

For local Docker deployment, see [the Yuque deployment procedure](src/cognee-yuque-connector/README.md).
