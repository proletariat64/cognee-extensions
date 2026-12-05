import { useCallback, useEffect, useState } from "react";
import localFetch from "@/modules/instances/localFetch";

export const button = "rounded-lg border border-white/20 px-3 py-2 text-sm text-[var(--color-cognee-fg,#EDECEA)] disabled:opacity-40";
export const message = (error: unknown) => error instanceof Error ? error.message : "DuckDB request failed.";

export async function request<T>(path: string, method = "GET", body?: object): Promise<T> {
  const response = await localFetch(path, {
    method,
    headers: body ? { "Content-Type": "application/json" } : undefined,
    body: body ? JSON.stringify(body) : undefined,
  });
  return response.json();
}

export function useDuckdbConnections() {
  const [ids, setIds] = useState<string[]>();
  const [error, setError] = useState("");
  const refresh = useCallback(async () => {
    setError("");
    try {
      const result = await request<{dataset_ids: string[]}>("/v1/integrations/duckdb/saved-datasets");
      setIds(result.dataset_ids);
    } catch (err) {
      setError(message(err));
    }
  }, []);
  useEffect(() => { void refresh(); }, [refresh]);
  return {ids, error, refresh};
}
