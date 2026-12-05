"use client";

import { useEffect, useState } from "react";
import { request, button, message } from "./DuckdbApi";

interface BuildResult {
  status: "completed";
  facts: number;
}

const field = "w-full rounded-lg border border-white/20 bg-[#151515] p-2 text-[var(--color-cognee-fg,#EDECEA)] [color-scheme:dark]";

export default function DuckdbTemporal({ path, selected }: { path: string; selected: string[] }) {
  const [relation, setRelation] = useState("");
  const [columns, setColumns] = useState<string[]>([]);
  const [column, setColumn] = useState("");
  const [start, setStart] = useState("");
  const [end, setEnd] = useState("");
  const [error, setError] = useState("");
  const [result, setResult] = useState<BuildResult>();
  const [discovering, setDiscovering] = useState(false);
  const [building, setBuilding] = useState(false);
  const chosen = selected.includes(relation) ? relation : selected[0] ?? "";

  useEffect(() => {
    let active = true;
    setColumns([]); setColumn(""); setResult(undefined); setError("");
    if (!chosen) { setDiscovering(false); return; }
    setDiscovering(true);
    request<{columns: string[]}>(path + "?" + new URLSearchParams({relation: chosen})).then(response => {
      if (active) { setColumns(response.columns); setColumn(response.columns[0] ?? ""); }
    }).catch(err => { if (active) setError(message(err)); })
      .finally(() => { if (active) setDiscovering(false); });
    return () => { active = false; };
  }, [chosen, path]);

  async function build() {
    setBuilding(true); setError(""); setResult(undefined);
    try {
      const response = await request<BuildResult>(path, "POST", {relation: chosen, event_column: column, start, end});
      setResult(response);
    } catch (err) { setError(message(err)); }
    finally { setBuilding(false); }
  }

  return <section className="flex flex-col gap-3 rounded-lg border border-white/20 p-4">
    <h3 className="text-base font-semibold">Temporal graph</h3>
    <p className="text-sm">Build daily record counts for an explicit business-date interval.</p>
    <label>Table
      <select className={field} value={chosen} disabled={building || selected.length === 0}
        onChange={event => setRelation(event.target.value)}>
        {selected.map(table => <option key={table} value={table}>{table}</option>)}
      </select>
    </label>
    <label>Business date
      <select className={field} value={column} disabled={building || discovering || !columns.length}
        onChange={event => setColumn(event.target.value)}>
        {columns.map(name => <option value={name} key={name}>{name}</option>)}
      </select>
    </label>
    <div className="flex flex-wrap gap-3">
      <label>From <input type="date" className={field} value={start} disabled={building}
        onChange={event => setStart(event.target.value)} /></label>
      <label>Through <input type="date" className={field} value={end} min={start} disabled={building}
        onChange={event => setEnd(event.target.value)} /></label>
    </div>
    <button className={button} disabled={building || discovering || !chosen || !column || !start || !end || start > end}
      onClick={() => void build()}>Build daily counts</button>
    {building && <p role="status">Building temporal graph…</p>}
    {result && <p role="status">Completed: {result.facts} daily facts.</p>}
    {error && <p role="alert">{error}</p>}
  </section>;
}
