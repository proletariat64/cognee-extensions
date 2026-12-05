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

