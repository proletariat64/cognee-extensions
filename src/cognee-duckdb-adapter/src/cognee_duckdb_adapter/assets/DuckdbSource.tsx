"use client";

import { useEffect, useState, type ReactNode } from "react";
import Link from "next/link";
import localFetch from "@/modules/instances/localFetch";
import { HttpError } from "@/services/http/errors";
import ModalShell from "@/ui/elements/ModalShell";
import SdkSourceCard from "@/app/(app)/integrations/partials/SdkSourceCard";

export interface Relation {
  id: string;
  schema: string;
  name: string;
  records: number;
  columns: number;
  latest_update: string | null;
  update_kind: string | null;
}

export interface Connection {
  source: string;
  dataset_id: string | null;
  selected: string[];
  tables: Relation[];
}

const api = "/v1/integrations/duckdb";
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

export function TableSelection({ connection, selected, onChange }: {
  connection: Connection;
  selected: string[];
  onChange: (selected: string[]) => void;
}) {
  return (
    <div className="max-h-[50vh] overflow-auto">
      <table className="w-full border-collapse text-left text-sm">
        <thead><tr className="border-b border-white/20"><th>Table</th><th>Records</th><th>Columns</th><th>Latest update</th></tr></thead>
        <tbody>{connection.tables.map(table => (
          <tr key={table.id} className="border-b border-white/10">
            <td className="py-2">
              <label className="flex items-center gap-2"><input type="checkbox" checked={selected.includes(table.id)}
                onChange={event => onChange(event.target.checked ? [...selected, table.id] : selected.filter(id => id !== table.id))} />
                {table.schema}.{table.name}</label>
            </td>
            <td>{table.records.toLocaleString()}</td><td>{table.columns}</td>
            <td>{table.latest_update ? <>{table.latest_update} ({table.update_kind})</> : "—"}</td>
          </tr>
        ))}</tbody>
      </table>
      {connection.tables.length === 0 && <p>No tables or views found.</p>}
    </div>
  );
}

function SourceDialog({ onClose }: { onClose: () => void }) {
  const [sources, setSources] = useState<string[]>([]);
  const [source, setSource] = useState("");
  const [connection, setConnection] = useState<Connection>();
  const [selected, setSelected] = useState<string[]>([]);
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(true);
  useEffect(() => {
    let active = true;
    request<{sources: string[]}>(api + "/sources").then(result => {
      if (active) { setSources(result.sources); setBusy(false); }
    }).catch(error => { if (active) { setError(message(error)); setBusy(false); } });
    return () => { active = false; };
  }, []);
  async function discover() {
    setBusy(true); setError(""); setConnection(undefined);
    try {
      const result = await request<Connection>(api + "/discover", "POST", {source});
      setConnection(result); setSelected(result.selected);
    } catch (err) { setError(message(err)); }
    finally { setBusy(false); }
  }
  async function save() {
    if (!connection) return;
    setBusy(true); setError("");
    try {
      const result = await request<Connection>(api + "/connect", "POST", {source: connection.source, tables: selected});
      setConnection(result); setSelected(result.selected);
    } catch (err) { setError(message(err)); }
    finally { setBusy(false); }
  }
  return (
    <ModalShell onClose={busy ? () => {} : onClose} label="Connect DuckDB" width={760}>
      <div className="flex flex-col gap-4 text-[var(--color-cognee-fg,#EDECEA)]">
        <h2 className="text-lg font-semibold">Connect DuckDB</h2>
        <label>Database file
          <input aria-label="Database file" list="duckdb-files" value={source} disabled={busy}
            onChange={event => {setSource(event.target.value); setConnection(undefined);}}
            className="mt-1 w-full rounded-lg border border-white/20 bg-transparent p-2" />
          <datalist id="duckdb-files">{sources.map(path => <option value={path} key={path} />)}</datalist>
        </label>
        <button className={button} disabled={!source || busy} onClick={() => void discover()}>Discover tables</button>
        {connection && <>
          <TableSelection connection={connection} selected={selected} onChange={setSelected} />
          <button className={button} disabled={busy} onClick={() => void save()}>Save tables</button>
          {connection.dataset_id && <Link href={"/datasets/" + connection.dataset_id}>Open Dataset</Link>}
        </>}
        {busy && <p role="status">Loading…</p>}
        {error && <p role="alert">{error}</p>}
        <button className={button} disabled={busy} onClick={onClose}>Close</button>
      </div>
    </ModalShell>
  );
}

export default function DuckdbIntegrationCard() {
  const [open, setOpen] = useState(false);
  return <>
    <SdkSourceCard name="DuckDB" description="Local databases and selected tables" logo="duckdb" initials="Db" color="#FFC107"
      status="disconnected" healthText="" actionLabel="Connect" onAction={() => setOpen(true)} />
    {open && <SourceDialog onClose={() => setOpen(false)} />}
  </>;
}

export function DuckdbDatasetPanel({ datasetId, fallback }: {datasetId: string; fallback: ReactNode}) {
  const [connection, setConnection] = useState<Connection>();
  const [selected, setSelected] = useState<string[]>([]);
  const [normal, setNormal] = useState(false);
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(true);
  const path = "/v1/datasets/" + datasetId + "/duckdb";
  async function load() {
    setBusy(true); setError("");
    try {
      const result = await request<Connection>(path);
      setConnection(result); setSelected(result.selected);
    } catch (err) {
      if (err instanceof HttpError && err.status === 404) setNormal(true);
      else setError(message(err));
    } finally { setBusy(false); }
  }
  useEffect(() => { void load(); }, [datasetId]);
  async function save() {
    setBusy(true); setError("");
    try {
      const result = await request<Connection>(path, "PUT", {tables:selected});
      setConnection(result); setSelected(result.selected);
    } catch (err) { setError(message(err)); }
    finally { setBusy(false); }
  }
  if (normal) return <>{fallback}</>;
  return (
    <section className="flex flex-1 min-w-0 flex-col gap-4 overflow-auto p-5 text-[var(--color-cognee-fg,#EDECEA)]">
      <h2 className="text-lg font-semibold">DuckDB tables</h2>
      {connection && <>
        <p className="break-all text-sm">{connection.source}</p>
        <TableSelection connection={connection} selected={selected} onChange={setSelected} />
        <button className={button} disabled={busy} onClick={() => void save()}>Save tables</button>
      </>}
      <button className={button} disabled={busy} onClick={() => void load()}>Refresh statistics</button>
      {busy && <p role="status">Loading…</p>}
      {error && <p role="alert">{error}</p>}
    </section>
  );
}
