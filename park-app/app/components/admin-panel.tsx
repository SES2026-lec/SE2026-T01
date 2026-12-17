"use client";

import { useEffect, useState, type FormEvent } from "react";
import type { Report } from "../lib/reports";

export default function AdminPanel({ onClose, onChanged }: { onClose: () => void; onChanged: () => void | Promise<void> }) {
  const [authenticated, setAuthenticated] = useState(false);
  const [password, setPassword] = useState("");
  const [reports, setReports] = useState<Report[]>([]);
  const [edits, setEdits] = useState<Record<string, { title: string; memo: string }>>({});
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);

  useEffect(() => {
    function onKeyDown(event: KeyboardEvent) { if (event.key === "Escape") onClose(); }
    window.addEventListener("keydown", onKeyDown);
    return () => window.removeEventListener("keydown", onKeyDown);
  }, [onClose]);

  async function loadReports() {
    const response = await fetch("/api/reports", { cache: "no-store" });
    if (!response.ok) throw new Error("投稿一覧を読み込めませんでした。");
    const data = await response.json();
    setReports(data.reports ?? []);
    setEdits(Object.fromEntries((data.reports as Report[]).map((report) => [report.id, { title: report.title, memo: report.memo }])));
  }

  async function login(event: FormEvent<HTMLFormElement>) {
    event.preventDefault(); setBusy(true); setError("");
    try {
      const response = await fetch("/api/admin/login", { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ password }) });
      const data = await response.json();
      if (!response.ok) throw new Error(data.error ?? "ログインできませんでした。");
      await loadReports(); setAuthenticated(true); setPassword("");
    } catch (reason) { setError(reason instanceof Error ? reason.message : "ログインできませんでした。"); }
    finally { setBusy(false); }
  }

  async function moderate(report: Report, status: "published" | "rejected") {
    setBusy(true); setError("");
    try {
      const edit = edits[report.id] ?? { title: report.title, memo: report.memo };
      const response = await fetch(`/api/reports/${report.id}`, { method: "PATCH", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ ...edit, status }) });
      const data = await response.json();
      if (!response.ok) throw new Error(data.error ?? "更新できませんでした。");
      await loadReports(); await onChanged();
    } catch (reason) { setError(reason instanceof Error ? reason.message : "更新できませんでした。"); }
    finally { setBusy(false); }
  }

  return (
    <div className="fixed inset-0 z-[2100] flex items-end justify-center bg-slate-950/45 p-0 sm:items-center sm:p-4">
      <button type="button" aria-label="閉じる" className="absolute inset-0" onClick={onClose} />
      <section role="dialog" aria-modal="true" aria-labelledby="admin-title" className="relative z-10 max-h-[90dvh] w-full max-w-2xl overflow-y-auto rounded-t-3xl bg-white p-4 shadow-2xl sm:rounded-3xl sm:p-6">
        <div className="flex items-center justify-between"><div><p className="text-xs font-semibold text-emerald-700">投稿の確認・修正</p><h2 id="admin-title" className="text-xl font-semibold text-slate-900">管理者</h2></div><button type="button" onClick={onClose} className="rounded-full px-3 py-2 text-sm text-slate-500 hover:bg-slate-100">閉じる</button></div>
        {error ? <p role="alert" className="mt-3 rounded-xl bg-red-50 p-3 text-sm text-red-700">{error}</p> : null}
        {!authenticated ? <form onSubmit={login} className="mt-5"><label htmlFor="admin-password" className="text-sm font-medium text-slate-800">管理者パスワード</label><input id="admin-password" type="password" autoComplete="current-password" value={password} onChange={(event) => setPassword(event.target.value)} className="mt-1.5 w-full rounded-xl border border-slate-200 bg-slate-50 px-3 py-3 text-base"/><button disabled={busy} className="mt-3 w-full rounded-xl bg-slate-900 px-4 py-3 font-semibold text-white disabled:opacity-50">{busy ? "確認中…" : "ログイン"}</button></form> : <div className="mt-4 space-y-3">{reports.length ? reports.map((report) => <article key={report.id} className="rounded-2xl border border-slate-200 p-4"><div className="mb-2 flex items-center justify-between gap-2"><span className="text-xs text-slate-500">{report.status === "pending" ? "確認待ち" : report.status === "published" ? "公開中" : "差し戻し"}</span><span className="text-xs text-slate-400">{new Date(report.createdAt).toLocaleString("ja-JP")}</span></div><label className="block text-xs text-slate-500">タイトル<input value={edits[report.id]?.title ?? report.title} maxLength={60} onChange={(event) => setEdits((current) => ({ ...current, [report.id]: { ...(current[report.id] ?? { title: report.title, memo: report.memo }), title: event.target.value } }))} className="mt-1 w-full rounded-lg border border-slate-200 px-3 py-2 text-sm text-slate-900"/></label><label className="mt-2 block text-xs text-slate-500">メモ<textarea value={edits[report.id]?.memo ?? report.memo} maxLength={400} rows={2} onChange={(event) => setEdits((current) => ({ ...current, [report.id]: { ...(current[report.id] ?? { title: report.title, memo: report.memo }), memo: event.target.value } }))} className="mt-1 w-full rounded-lg border border-slate-200 px-3 py-2 text-sm text-slate-900"/></label><div className="mt-3 flex flex-wrap gap-2"><button type="button" disabled={busy} onClick={() => moderate(report, "published")} className="rounded-lg bg-emerald-700 px-3 py-2 text-xs font-semibold text-white disabled:opacity-50">修正を保存して公開</button>{report.status !== "rejected" ? <button type="button" disabled={busy} onClick={() => moderate(report, "rejected")} className="rounded-lg bg-slate-100 px-3 py-2 text-xs font-semibold text-slate-700 disabled:opacity-50">差し戻す</button> : null}</div></article>) : <p className="rounded-xl bg-slate-50 p-4 text-sm text-slate-500">投稿はまだありません。</p>}<button type="button" onClick={async () => { await fetch("/api/admin/login", { method: "DELETE" }); setAuthenticated(false); }} className="text-sm text-slate-500 underline">ログアウト</button></div>}
      </section>
    </div>
  );
}
