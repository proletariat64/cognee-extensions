"use client";

import { useEffect, useRef, useState } from "react";
import { request, button, message } from "./DuckdbApi";

interface BuildResult {
  status: "completed";
  facts: number;
  start: string;
  end: string;
  refreshed_at: string;
}

interface GraphStatus {
  status: "not_built" | "ready" | "pending";
  facts: number | null;
  imported_at: string | null;
}

const STATUS_LABEL: Record<GraphStatus["status"], string> = {
  ready: "Ready",
  pending: "Pending",
  not_built: "Not built",
};

const field = "w-full rounded-lg border border-white/20 bg-[#151515] p-2 text-[var(--color-cognee-fg,#EDECEA)] [color-scheme:dark]";

export default function DuckdbTemporal({ path, selected, disabled, onBuildingChange }: { path: string; selected: string[]; disabled: boolean; onBuildingChange: (busy: boolean) => void }) {
  const [relation, setRelation] = useState("");
  const [columns, setColumns] = useState<string[]>([]);
  const [column, setColumn] = useState("");
  const [start, setStart] = useState("");
  const [end, setEnd] = useState("");
  const [error, setError] = useState("");
  const [result, setResult] = useState<BuildResult>();
  const [discovering, setDiscovering] = useState(false);
  const [discoveryError, setDiscoveryError] = useState("");
  const [dateRetry, setDateRetry] = useState(0);
  const [building, setBuilding] = useState(false);
  const [graphStatus, setGraphStatus] = useState<GraphStatus>();
  const [statusError, setStatusError] = useState("");
  const [refreshCount, setRefreshCount] = useState(0);
  const chosen = selected.includes(relation) ? relation : selected[0] ?? "";
  const identity = JSON.stringify([path, chosen, column]);
  const currentIdentity = useRef(identity);
  currentIdentity.current = identity;

  useEffect(() => {
    let active = true;
    setColumns([]); setColumn(""); setResult(undefined); setError(""); setDiscoveryError("");
    if (!chosen) { setDiscovering(false); return; }
    setDiscovering(true);
    request<{columns: string[]}>(path + "?" + new URLSearchParams({relation: chosen})).then(response => {
      if (active) { setColumns(response.columns); setColumn(response.columns[0] ?? ""); }
    }).catch(err => { if (active) setDiscoveryError(message(err)); })
      .finally(() => { if (active) setDiscovering(false); });
    return () => { active = false; };
  }, [chosen, path, dateRetry]);

  useEffect(() => {
    let active = true;
    setGraphStatus(undefined); setStatusError("");
    if (!chosen || !column) return;
    const query = new URLSearchParams({relation: chosen, event_column: column});
    request<GraphStatus>(path + "/status?" + query).then(response => {
      if (active) setGraphStatus(response);
    }).catch(err => { if (active) setStatusError(message(err)); });
    return () => { active = false; };
  }, [chosen, column, path, refreshCount]);

  async function build() {
    const started = identity;
    setBuilding(true); onBuildingChange(true); setError(""); setResult(undefined);
    try {
      const response = await request<BuildResult>(path, "POST", {relation: chosen, event_column: column, start, end});
      if (currentIdentity.current === started) setResult(response);
    } catch (err) {
      if (currentIdentity.current === started) setError("Graph refresh failed: " + message(err));
    } finally {
      setBuilding(false); onBuildingChange(false); setRefreshCount(count => count + 1);
    }
  }

  return <section className="flex flex-col gap-3 rounded-lg border border-white/20 p-4">
    <h3 className="text-base font-semibold">Temporal graph</h3>
    <p className="text-sm">Build daily record counts for an explicit business-date interval.</p>
    <label>Table
      <select className={field} value={chosen} disabled={disabled || building || selected.length === 0}
        onChange={event => setRelation(event.target.value)}>
        {selected.map(table => <option key={table} value={table}>{table}</option>)}
      </select>
    </label>
    <label>Business date
      <select className={field} value={column} disabled={disabled || building || discovering || !columns.length}
        onChange={event => { setColumn(event.target.value); setResult(undefined); setError(""); }}>
        {columns.map(name => <option value={name} key={name}>{name}</option>)}
      </select>
    </label>
    {discoveryError && <>
      <p role="alert">{discoveryError}</p>
      <button className={button} disabled={disabled || building || discovering}
        onClick={() => setDateRetry(count => count + 1)}>Retry date columns</button>
    </>}
    <div className="flex flex-wrap gap-3">
      <label>From <input type="date" className={field} value={start} disabled={disabled || building}
        onChange={event => setStart(event.target.value)} /></label>
      <label>Through <input type="date" className={field} value={end} min={start} disabled={disabled || building}
        onChange={event => setEnd(event.target.value)} /></label>
    </div>
    {graphStatus && <div className="text-sm" aria-label="Graph status">
      <p>Graph status: {STATUS_LABEL[graphStatus.status]}</p>
      {graphStatus.status === "ready" && <p>{graphStatus.facts} materialized daily facts{graphStatus.imported_at && <> · Last graph import: {new Date(graphStatus.imported_at).toLocaleString()}</>}</p>}
    </div>}
    {statusError && <p role="alert">Graph status unavailable: {statusError}</p>}
    <button className={button} disabled={disabled || building || discovering || !chosen || !column || !start || !end || start > end}
      onClick={() => void build()}>{graphStatus?.status === "ready" ? "Refresh daily counts" : "Build daily counts"}</button>
    {building && <p role="status">Refreshing temporal graph…</p>}
    {result && <p role="status">Completed: {result.facts} daily facts refreshed for {result.start} through {result.end} at {new Date(result.refreshed_at).toLocaleString()}.</p>}
    {error && <p role="alert">{error}</p>}
  </section>;
}
