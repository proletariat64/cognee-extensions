# DuckDB deployed acceptance

Verified on 2026-12-05 for the DuckDB Dataset and Temporal Knowledge Base specification ([#20](https://github.com/proletariat64/cognee-extensions/issues/20), [#21–#25](https://github.com/proletariat64/cognee-extensions/issues/25)).

## Installed implementation

The tested implementation was integration commit `9fb3cdc`, built from the pinned Cognee upstream revision
`f63e43e4bc7df671ed3ca32a3dc4cdec616fb805` by the workspace deployment target.

| Component | Installed version |
| --- | --- |
| Cognee | 1.6.11 |
| DuckDB | 2.0.0 |
| DuckDB adapter | 0.1.0 |
| Yuque connector | 0.1.1 |
| DLT | 1.30.0 |
| LiteLLM | 1.112.0 |
| Isolated and production image pair | `cognee-extensions:deploy-8cc50cb81dddecf7` / `cognee-ui-extensions:deploy-8cc50cb81dddecf7` |

The configured OpenAI OAuth model was `chatgpt/gpt-6.1-terra` with medium reasoning and local FastEmbed embeddings. The existing concurrency limit of 3 and request rate of 10 per 60 seconds were retained.

## Isolated acceptance

The live-model instance used a synthetic source and document only. A separate isolated instance had a read-only mount of a real local operational source and deterministic SQL generation, with outbound Python connections disabled. Independent read-only DuckDB SQL provided the query oracle in both cases.

| Scenario | Observable outcome | Result |
| --- | --- | --- |
| Local source through browser | Connect, save selected relation, reopen the same Dataset, issue Search/Live SQL request and compare its executed result with independent SQL | Pass |
| Synthetic source through browser | Connect and save three selected relations, including a Parquet-backed view. Reopen and verify saved selection. Search/Live SQL uses the selected connection and returns the expected daily count of 120 | Pass |
| Explicit graph build | Build September 1–3 daily counts. Three dated facts materialized. Graph readiness persisted across browser reload | Pass |
| Exact decimal and JOIN | Natural-language retail query joins the selected category table and returns 60 records and decimal amount `615.00` | Pass |
| Parquet-backed view | Natural-language count returns the independently verified 405 rows from the mounted view | Pass |
| Empty period | Natural-language list query outside the fixture date range returns an empty row list successfully | Pass |
| Temporal query | Actual model extracts the requested September 1–2 interval and native Temporal retrieval returns both matching facts, 120 and 150 | Pass |
| Mixed Recall | Synthetic policy document contributes graph evidence about the retail category; the same Recall request returns independent exact SQL count evidence | Pass |
| Writer lock and recovery | Source write lock returns an explicit error. The prior graph remains ready and unchanged. Retry succeeds after releasing the writer | Pass |
| Repeat correction | Refresh September 1 twice after adding five source rows. The current graph contains counts 125, 150 and 135, with one logical fact per metric and day. Facts outside the refreshed interval retain their previous values | Pass |
| Current data and corrected graph | Subsequent real-model live SQL and Temporal retrieval return 125. Temporal retrieval excludes the prior value 120 | Pass |

The second and third days remain 150 and 135 in the graph even when the source's unrefreshed third day changes. Live SQL remains authoritative for current source data. Logical fact identity is the metric series and period; native DLT can assign a fresh graph row ID when the content changes.

## Production acceptance

The exact tested image pair was deployed to the existing local production Compose project. Existing configuration and authentication were retained. The source directory and scoped synthetic fixture were mounted read-only.

- Backend and frontend health checks succeeded.
- The same account authenticated successfully after deployment.
- The identifiers and item counts of all preexisting Datasets matched the pre-deployment snapshot.
- A separate synthetic Dataset could be connected, reopened and built through the browser. Two daily facts were materialized.
- Native Recall with the configured OAuth model returned three synthetic rows and exact decimal amount `7.00`.
- The existing separate mock instance remained available.
- The only new Dataset in the production snapshot was the scoped synthetic acceptance Dataset.

Local evidence contains the exact browser captures, API responses, independent SQL results, and pre/post deployment snapshots. Operational source paths, content, credentials, and raw private evidence are omitted from this public report.

## Build and regression gates

- `make check`: 33 passed, 8 skipped. The skipped tests require explicitly configured deployed fixtures.
- `make release`: completed the same checks and built all three independent package wheels and source distributions.
- Deployed Dataset/Recall and refresh regression tests were exercised against isolated synthetic fixtures in addition to the live-model acceptance scenarios.

The mixed policy query used Cognee's existing Hybrid fallback for a document without date anchors; it still returned graph and SQL evidence. The two explicit Temporal queries used dated facts without that fallback. A native session-analysis request during synthetic document cognify encountered a strict-schema `oneOf` rejection and used Cognee's existing schema demotion path. All adapter-specific live SQL, Temporal and mixed Recall assertions passed.
