# Yuque connector acceptance

This procedure exercises [the current-document contract](https://github.com/proletariat64/cognee-extensions/issues/8) through a deployed Cognee frontend and backend. Use a dedicated authorized Yuque repository and test-owned documents. Keep source records, titles, URLs, credentials, device links and full logs local. Use generic scenario names and counts in public results.

1. Record the backend and frontend image IDs, Cognee version, connector revision and Yuque CLI version. Confirm the running backend's LLM concurrency and rate settings. Budget one small document and a short answer per published state. Capture model request counts during each Refresh, separately from search. Pause on provider rate-limit errors.
2. Under the backend service account, complete the CLI's normal authorization flow. Sign in as the Cognee owner, open **Integrations → Yuque**, connect, and select the test repository. Reopen the picker to confirm the selection persisted. An expired CLI session should offer the authorization action; an unavailable service should report a connection failure.
3. Publish a short design with a unique test fact. Saving the selection starts sync. On later runs use **Refresh** and wait for completion. Open the resulting dataset, check its stored document count and label, then ask a question whose answer needs that fact. Verify the answer and open its citation. The link must have the expected title and lead to the exact source URL. Exercise a record from the final inventory page in the pagination scenario.
4. Refresh again with no source edits. Compare the source ID, Cognee data ID, stored count, skipped count, document-body reads and extraction calls. Expect the same membership, zero extra body reads and zero repeat extraction calls.
5. Publish a changed fact in the same source. Compare the CLI listing before and after publication and verify the same document ID and an advanced publication time. Refresh and retrieve again. Expect one current result, the new fact and its citation. Check the old fact is absent in the retrieved document.
6. In a disposable deployment, make a later CLI listing page fail after an earlier page succeeded. Check failed progress, degraded connection state, and preserved document membership. Restore complete listing and Refresh. Verify success, correct current knowledge and a usable connection.
7. Remove a test-owned document from the selected source, Refresh to completion, and verify its dataset membership and retrieved knowledge disappear. Disconnect through Integrations and verify the connection state. Separately exercise deselecting the last repository.
8. Run `make check`, verify CI on the exact reviewed revision, and record each scenario as passed, failed or pending with observed evidence. Distinguish live source authorization and model calls from captured CLI responses and deterministic model adapters.

For API inspection, read `GET /api/v1/integrations/yuque/connection` to obtain the account dataset UUID. Use `GET /api/v1/integrations/yuque/sync/progress` for each run's final state and counts, and `GET /api/v1/datasets/{dataset_id}/data` for stored membership. Use a dataset-scoped search, with a real question and UUID substituted:

```json
{
  "datasetIds": ["<test-dataset-uuid>"],
  "searchType": "RAG_COMPLETION",
  "query": "<question about the dedicated test fact>",
  "includeReferences": true,
  "verbose": true,
  "topK": 1
}
```

POST this body to `/api/v1/search`. Confirm the selected chunk in `objects_result` has the source `document_title` and `document_url`, its evidence identifies the stored data row and the answer contains the clickable citation. Use `CHUNKS_LEXICAL` for a low-cost exact-fact check. For a fully emptied dataset, Cognee can return an empty-data error.

## Browser recovery checks

Sign in to the deployed UI. Use Playwright request routing for `**/api/v1/integrations/yuque/**` in one browser context. Return a connected fixture account from `GET connection` with `connected: true`, `providerAccountId: "fixture"` and `accountLabel: "Fixture"`. Open **Manage Yuque**. Capture mutation requests in the browser route handler.

1. Return `syncStatus: "degraded"` on the connection, `{"resources":[],"selected":[]}` on the repository list, and a latest progress record with state `failed` and phase `finalizing`. Click **Refresh**. Verify exactly one POST to `sync?account_id=fixture`. Return `{"accepted":true}` and verify **Refresh requested.**
2. Return a healthy connection and HTTP 502 from `GET sync/progress` and the first `GET resources`. Verify the card shows **Connected** and the dialog reports both failures. Click **Retry repository list**. Return one unchecked fixture repository and verify it appears in the same dialog.
3. Select the fixture repository and hold the `PUT resources` response. Press Escape while the request is pending. Verify the dialog stays open. Complete the PUT with the selected ID. Verify the box stays checked and **Save selection** becomes disabled.

## Verified implementation evidence

For connector revision `282335b`, the installed Cognee 1.6.11 host tests exercised the actual SQLite DLT merge path. Consecutive scans staged the original row, replayed it with zero additional body fetches, and replaced it with the edited body under the same source ID. The host formatter rendered the Yuque title and URL for selected citation evidence. A dedicated authorized Yuque CLI read verified a stable source ID, advancing publication time and the new Markdown after a published edit. These checks cover the component boundaries. Record the installed frontend-to-retrieval run separately in [the acceptance ticket](https://github.com/proletariat64/cognee-extensions/issues/13).
