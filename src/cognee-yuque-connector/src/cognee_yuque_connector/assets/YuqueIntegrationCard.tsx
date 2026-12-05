"use client";

import { useEffect, useState } from "react";
import localFetch from "@/modules/instances/localFetch";
import ModalShell from "@/ui/elements/ModalShell";
import SdkSourceCard, { type SdkSourceStatus } from "./SdkSourceCard";

interface Connection {
  connected: boolean;
  providerAccountId?: string;
  accountLabel?: string;
  disconnectedBy?: string;
  syncStatus?: string;
  storedItems?: number;
  datasetId?: string;
}

interface Resources {
  resources: { id: string; name: string; description?: string }[];
  selected: string[];
}

interface Progress {
  latest: { state: string; phase: string; completed?: number; total?: number; unit?: string } | null;
}

async function request<T>(path: string, init?: RequestInit): Promise<T> {
  const response = await localFetch("/v1/integrations/yuque/" + path, init);
  return response.json();
}

function accountPath(path: string, id: string) {
  return path + "?account_id=" + encodeURIComponent(id);
}

function message(error: unknown) {
  return error instanceof Error ? error.message : "Yuque request failed.";
}

const button = "cursor-pointer rounded-lg border border-white/20 px-3 py-1.5 text-sm text-[var(--color-cognee-fg,#EDECEA)] disabled:opacity-40";

export default function YuqueIntegrationCard() {
  const [opened, setOpened] = useState(false);
  const [connection, setConnection] = useState<Connection>();
  const [progress, setProgress] = useState<Progress>();
  const [resources, setResources] = useState<Resources>();
  const [resourceError, setResourceError] = useState("");
  const [resourceAttempt, setResourceAttempt] = useState(0);
  const [progressError, setProgressError] = useState("");
  const [selected, setSelected] = useState<string[]>([]);
  const [error, setError] = useState("");
  const [statusError, setStatusError] = useState("");
  const [notice, setNotice] = useState("");
  const [busy, setBusy] = useState(false);
  const [revision, setRevision] = useState(0);
  const account = connection?.connected ? connection.providerAccountId : undefined;

  useEffect(() => {
    let disposed = false;
    let timer: ReturnType<typeof setTimeout>;
    async function update() {
      try {
        const status = await request<Connection>("connection");
        if (disposed) return;
        setConnection(status);
        setStatusError("");
      } catch (err) {
        if (!disposed) setStatusError(message(err));
      } finally {
        if (!disposed) timer = setTimeout(update, 10000);
      }
    }
    void update();
    return () => { disposed = true; clearTimeout(timer); };
  }, [opened, revision]);

  useEffect(() => {
    setProgress(undefined);
    setProgressError("");
    if (!opened || !account) return;
    let disposed = false;
    let timer: ReturnType<typeof setTimeout>;
    async function update(id: string) {
      try {
        const current = await request<Progress>(accountPath("sync/progress", id));
        if (disposed) return;
        setProgress(current);
        setProgressError("");
      } catch (err) {
        if (disposed) return;
        setProgress(undefined);
        setProgressError(message(err));
      } finally {
        if (!disposed) timer = setTimeout(() => void update(id), 10000);
      }
    }
    void update(account);
    return () => { disposed = true; clearTimeout(timer); };
  }, [opened, account, revision]);

  useEffect(() => {
    setResources(undefined);
    setResourceError("");
    if (!opened || !account) return;
    let cancelled = false;
    request<Resources>(accountPath("resources", account)).then(result => {
      if (!cancelled) { setResources(result); setSelected(result.selected); }
    }).catch(err => {
      if (!cancelled) setResourceError(message(err));
    });
    return () => { cancelled = true; };
  }, [opened, account, resourceAttempt]);

  async function act(action: () => Promise<void>) {
    setError(""); setNotice(""); setBusy(true);
    try { await action(); }
    catch (err) { setError(message(err)); }
    finally { setBusy(false); setRevision(n => n + 1); }
  }

  const authHelp = "Run yuque --force whoami in the Cognee backend, then connect again.";
  const attention = connection?.syncStatus === "degraded";
  const latest = progress?.latest;
  const dirty = resources && (selected.length !== resources.selected.length ||
    selected.some(id => !resources.selected.includes(id)));
  let status: SdkSourceStatus | undefined;
  if (statusError) status = "unavailable";
  else if (connection && !account) status = "disconnected";
  else if (account) status = attention ? "needs_attention" : "connected";
  return (
    <>
      <SdkSourceCard name="Yuque" description="Published documents from selected knowledge repositories."
        logo="" initials="YQ" color="#186746"
        status={status}
        healthText={connection?.syncStatus === "syncing" ? "Syncing…" : (connection?.storedItems ?? 0) + " items stored"}
        actionLabel={account ? "Manage" : "Connect"}
        onAction={() => { setError(""); setNotice(""); setOpened(true); }} />
      {opened && <ModalShell label="Yuque integration" width={520} onClose={() => { if (!busy) setOpened(false); }}>
        <div className="flex flex-col gap-4 text-[var(--color-cognee-fg,#EDECEA)]">
          <h2 className="text-lg font-semibold">Yuque</h2>
          {connection?.disconnectedBy === "provider" && <p>{authHelp}</p>}
          {statusError && <p role="alert" className="text-[var(--color-cognee-danger-fg,#FF8A8A)]">{statusError}</p>}
          {error && <p role="alert" className="text-[var(--color-cognee-danger-fg,#FF8A8A)]">{error}</p>}
          {notice && <p role="status">{notice}</p>}
          {!account ? (
            <button className={button} disabled={busy || !connection} onClick={() => void act(async () => {
              await request("connect", { method: "POST" });
              setNotice("Connected to the active Yuque CLI session.");
            })}>Connect using Yuque CLI</button>
          ) : <>
            <p>{connection?.accountLabel}</p>
            <fieldset disabled={busy || !resources} className="grid max-h-64 overflow-auto gap-2">
              <legend>Knowledge repositories</legend>
              {!resources && !resourceError && <p>Loading repositories…</p>}
              {resources?.resources.length === 0 && <p>No accessible repositories.</p>}
              {resources?.resources.map(repo => (
                  <label key={repo.id} className="flex gap-2 items-start">
                    <input type="checkbox" checked={selected.includes(repo.id)}
                      onChange={e => setSelected(e.target.checked ? [...selected, repo.id] : selected.filter(id => id !== repo.id))} />
                    <span>{repo.name}<small className="block opacity-70">{repo.description}</small></span>
                  </label>
                ))}
            </fieldset>
            {resourceError && <>
              <p role="alert" className="text-[var(--color-cognee-danger-fg,#FF8A8A)]">{resourceError}</p>
              <button className={button} disabled={busy} onClick={() => setResourceAttempt(n => n + 1)}>Retry repository list</button>
            </>}
            {progressError && <p role="alert" className="text-[var(--color-cognee-danger-fg,#FF8A8A)]">Sync progress unavailable. {progressError}</p>}
            {latest && <p role="status">
              {latest.state} · {latest.phase}
              {typeof latest.completed === "number" && " · " + latest.completed + (typeof latest.total === "number" ? "/" + latest.total : "") + " " + (latest.unit ?? "")}
            </p>}
            {attention && <p role="alert" className="text-[var(--color-cognee-danger-fg,#FF8A8A)]">Refresh needs attention. Check the CLI session and retry.</p>}
            {connection?.datasetId && <a className="underline" href={`/datasets/${encodeURIComponent(connection.datasetId)}`}>View in Brain</a>}
            <div className="flex flex-wrap gap-2">
              <button className={button} disabled={busy || !resources || !dirty}
                onClick={() => void act(async () => {
                  const result = await request<{ selected: string[] }>(accountPath("resources", account), {
                    method: "PUT", headers: { "Content-Type": "application/json" },
                    body: JSON.stringify({ resourceIds: selected }),
                  });
                  setResources(current => current && ({ ...current, selected: result.selected }));
                  setNotice("Selection saved.");
                })}>Save selection</button>
              <button className={button} disabled={busy || dirty || connection?.syncStatus === "syncing"}
                onClick={() => void act(async () => {
                  const result = await request<{ accepted: boolean }>(accountPath("sync", account), { method: "POST" });
                  setNotice(result.accepted ? "Refresh requested." : "Refresh already running.");
                })}>Refresh</button>
              <button className={button} disabled={busy} onClick={() => void act(async () => {
                await request(accountPath("connection", account), { method: "DELETE" });
                setNotice("Disconnected from Yuque.");
              })}>Disconnect</button>
            </div>
          </>}
        </div>
      </ModalShell>}
    </>
  );
}
