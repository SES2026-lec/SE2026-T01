"use client";

import dynamic from "next/dynamic";
import { useEffect, useId, useState, type FormEvent } from "react";
import {
  DANGER_TYPES,
  dangerTypeById,
  type DangerType,
  type MapPoint,
  type Report,
  type ReportNotice,
} from "../lib/reports";
import AdminPanel from "./admin-panel";

const ParkMap = dynamic(() => import("./park-map"), {
  ssr: false,
  loading: () => (
    <div className="flex h-full w-full items-center justify-center bg-[#e7eef2] text-sm text-slate-600">
      地図を読み込んでいます…
    </div>
  ),
});

export default function ParkApp() {
  const [reports, setReports] = useState<Report[] | null>(null);
  const [draft, setDraft] = useState<MapPoint | null>(null);
  const [authorId, setAuthorId] = useState("");
  const [notices, setNotices] = useState<ReportNotice[]>([]);
  const [showNotices, setShowNotices] = useState(false);
  const [showAdmin, setShowAdmin] = useState(false);

  useEffect(() => {
    let active = true;
    const refresh = async () => {
      try {
        let clientId = window.localStorage.getItem("park-app-author-id");
        if (!clientId) {
          clientId = crypto.randomUUID();
          window.localStorage.setItem("park-app-author-id", clientId);
        }
        const [reportResponse, noticeResponse] = await Promise.all([
          fetch("/api/reports", { cache: "no-store" }),
          fetch(`/api/notifications?authorId=${encodeURIComponent(clientId)}`, { cache: "no-store" }),
        ]);
        const reportData = await reportResponse.json();
        const noticeData = await noticeResponse.json();
        if (active) {
          setAuthorId(clientId);
          setReports(reportData.reports ?? []);
          setNotices(noticeData.notifications ?? []);
        }
      } catch {
        if (active) setReports([]);
      }
    };
    void refresh();
    const timer = window.setInterval(refresh, 20000);
    return () => { active = false; window.clearInterval(timer); };
  }, []);

  const visibleReports = (reports ?? []).filter((report) => report.status === "published");
  const unreadNotices = notices.filter((notice) => !notice.readAt).length;

  return (
    <div className="relative h-dvh w-full overflow-hidden bg-[#e7eef2]">
      <ParkMap
        reports={visibleReports}
        onMapClick={(lat, lng) => {
          if (draft) return;
          setDraft({ lat, lng });
        }}
      />

      <header className="pointer-events-none absolute inset-x-0 top-0 z-[500] p-3 sm:p-4">
        <div className="pointer-events-auto rounded-2xl bg-white/95 p-3 shadow-lg ring-1 ring-slate-900/10 backdrop-blur sm:max-w-sm">
          <div className="flex items-start justify-between gap-3">
            <div>
              <p className="text-xs font-semibold tracking-wide text-emerald-700">
                八王子市周辺
              </p>
              <h1 className="text-lg font-semibold tracking-tight text-slate-900">
                公園の危険情報
              </h1>
            </div>
            <span className="rounded-full bg-slate-900 px-2.5 py-1 text-xs font-medium text-white">
              {visibleReports.length}件
            </span>
          </div>
          <p className="mt-1 text-sm leading-5 text-slate-600">
            地図をタップして、危険の場所を投稿できます。ピンをタップすると詳細が見られます。
          </p>
          <ul className="mt-2 flex flex-wrap gap-1.5">
            {DANGER_TYPES.map((item) => (
              <li
                key={item.id}
                className="inline-flex items-center gap-1.5 rounded-full bg-slate-100 px-2 py-1 text-xs text-slate-700"
              >
                <span
                  className="inline-block size-2.5 rounded-full"
                  style={{ background: item.color }}
                />
                {item.label}
              </li>
            ))}
          </ul>
          <div className="mt-3 flex gap-2">
            <button type="button" onClick={() => setShowNotices((value) => !value)} className="rounded-full bg-emerald-50 px-3 py-1.5 text-xs font-medium text-emerald-800">
              お知らせ{unreadNotices ? ` ${unreadNotices}件` : ""}
            </button>
            <button type="button" onClick={() => setShowAdmin(true)} className="rounded-full bg-slate-100 px-3 py-1.5 text-xs text-slate-700">管理者</button>
          </div>
        </div>
      </header>

      {showNotices ? (
        <section className="absolute left-3 top-52 z-[600] max-h-[55dvh] w-[min(22rem,calc(100vw-1.5rem))] overflow-y-auto rounded-2xl bg-white p-4 shadow-xl sm:left-4 sm:top-56" aria-label="お知らせ">
          <div className="flex items-center justify-between"><h2 className="font-semibold text-slate-900">投稿のお知らせ</h2><button type="button" onClick={() => setShowNotices(false)} className="text-sm text-slate-500">閉じる</button></div>
          {notices.length ? <ul className="mt-3 space-y-2">{notices.map((notice) => <li key={notice.id} className={`rounded-xl p-3 text-sm ${notice.readAt ? "bg-slate-50 text-slate-600" : "bg-emerald-50 text-slate-800"}`}>{notice.message}<p className="mt-1 text-xs text-slate-400">{new Date(notice.createdAt).toLocaleString("ja-JP")}</p></li>)}</ul> : <p className="mt-3 text-sm text-slate-500">まだお知らせはありません。</p>}
          {unreadNotices > 0 ? <button type="button" className="mt-3 text-xs text-emerald-800 underline" onClick={async () => { await fetch("/api/notifications", { method: "PATCH", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ authorId }) }); setNotices((items) => items.map((item) => ({ ...item, readAt: item.readAt ?? new Date().toISOString() }))); }}>すべて既読にする</button> : null}
        </section>
      ) : null}

      {showAdmin ? <AdminPanel onClose={() => setShowAdmin(false)} onChanged={async () => { const response = await fetch("/api/reports", { cache: "no-store" }); const data = await response.json(); setReports(data.reports ?? []); }} /> : null}

      {draft ? (
        <ReportDialog
          point={draft}
          onClose={() => setDraft(null)}
          authorId={authorId}
          onSubmit={async (report) => {
            const response = await fetch("/api/reports", { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ ...report, authorId }) });
            if (!response.ok) throw new Error("投稿を保存できませんでした。時間をおいて再度お試しください。");
            const result = await response.json();
            setReports((current) => [result.report, ...(current ?? [])]);
            setDraft(null);
          }}
        />
      ) : null}
    </div>
  );
}

function ReportDialog({
  point,
  onClose,
  onSubmit,
  authorId,
}: {
  point: MapPoint;
  onClose: () => void;
  onSubmit: (report: Report) => Promise<void>;
  authorId: string;
}) {
  const titleId = useId();
  const [type, setType] = useState<DangerType>("equipment");
  const [title, setTitle] = useState("");
  const [memo, setMemo] = useState("");
  const [error, setError] = useState("");
  const [saving, setSaving] = useState(false);

  useEffect(() => {
    function onKeyDown(event: KeyboardEvent) {
      if (event.key === "Escape") onClose();
    }
    window.addEventListener("keydown", onKeyDown);
    return () => window.removeEventListener("keydown", onKeyDown);
  }, [onClose]);

  function handleSubmit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const trimmedTitle = title.trim();
    if (!trimmedTitle) {
      setError("タイトルを入力してください");
      return;
    }
    setSaving(true);
    void onSubmit({
      id: crypto.randomUUID(),
      lat: point.lat,
      lng: point.lng,
      type,
      title: trimmedTitle,
      memo: memo.trim(),
      createdAt: new Date().toISOString(),
      authorId,
    }).catch((reason: unknown) => {
      setError(reason instanceof Error ? reason.message : "投稿に失敗しました。");
    }).finally(() => setSaving(false));
  }

  const selected = dangerTypeById(type);

  return (
    <div className="fixed inset-0 z-[2000] flex items-end justify-center bg-slate-950/45 p-0 sm:items-center sm:p-4">
      <button
        type="button"
        aria-label="閉じる"
        className="absolute inset-0 cursor-default"
        onClick={onClose}
      />
      <form
        role="dialog"
        aria-modal="true"
        aria-labelledby={titleId}
        onSubmit={handleSubmit}
        className="relative z-10 max-h-[min(92dvh,720px)] w-full max-w-md overflow-y-auto rounded-t-3xl bg-white px-4 pt-3 pb-[max(1.25rem,env(safe-area-inset-bottom))] shadow-2xl sm:rounded-3xl sm:p-5"
      >
        <div className="mx-auto mb-3 h-1.5 w-10 rounded-full bg-slate-200 sm:hidden" />
        <div className="flex items-start justify-between gap-3">
          <div>
            <p className="text-xs font-semibold text-emerald-700">危険情報を投稿</p>
            <h2 id={titleId} className="text-xl font-semibold text-slate-900">
              この場所の危険
            </h2>
            <p className="mt-1 text-xs text-slate-500">
              {point.lat.toFixed(5)}, {point.lng.toFixed(5)}
            </p>
          </div>
          <button
            type="button"
            onClick={onClose}
            className="rounded-full px-3 py-1.5 text-sm text-slate-500 hover:bg-slate-100"
          >
            閉じる
          </button>
        </div>

        <fieldset className="mt-4">
          <legend className="text-sm font-medium text-slate-800">危険の種類</legend>
          <div className="mt-2 grid grid-cols-2 gap-2">
            {DANGER_TYPES.map((item) => {
              const active = item.id === type;
              return (
                <label
                  key={item.id}
                  className={`flex cursor-pointer items-center gap-2 rounded-xl border px-3 py-3 text-sm ${
                    active
                      ? "border-transparent text-white"
                      : "border-slate-200 bg-slate-50 text-slate-800"
                  }`}
                  style={active ? { background: item.color } : undefined}
                >
                  <input
                    type="radio"
                    name="danger-type"
                    value={item.id}
                    checked={active}
                    onChange={() => setType(item.id)}
                    className="sr-only"
                  />
                  <span
                    className={`inline-flex size-6 items-center justify-center rounded-full text-xs font-bold ${
                      active ? "bg-white/20 text-white" : "text-white"
                    }`}
                    style={active ? undefined : { background: item.color }}
                  >
                    {item.short}
                  </span>
                  {item.label}
                </label>
              );
            })}
          </div>
        </fieldset>

        <label className="mt-4 block text-sm font-medium text-slate-800" htmlFor="report-title">
          タイトル
        </label>
        <input
          id="report-title"
          value={title}
          onChange={(event) => {
            setTitle(event.target.value);
            if (error) setError("");
          }}
          maxLength={60}
          placeholder="例: ブランコの鎖が外れている"
          className="mt-1.5 w-full rounded-xl border border-slate-200 bg-slate-50 px-3 py-3 text-base text-slate-900 outline-none ring-emerald-600 placeholder:text-slate-400 focus:border-emerald-600 focus:ring-2"
          autoFocus
        />

        <label className="mt-4 block text-sm font-medium text-slate-800" htmlFor="report-memo">
          詳細メモ
        </label>
        <textarea
          id="report-memo"
          value={memo}
          onChange={(event) => setMemo(event.target.value)}
          maxLength={400}
          rows={4}
          placeholder="見つけた状況や、気をつけたいことを書いてください"
          className="mt-1.5 w-full resize-none rounded-xl border border-slate-200 bg-slate-50 px-3 py-3 text-base text-slate-900 outline-none ring-emerald-600 placeholder:text-slate-400 focus:border-emerald-600 focus:ring-2"
        />

        {error ? <p className="mt-2 text-sm text-red-600">{error}</p> : null}

        <button
          type="submit"
          className="mt-4 w-full rounded-xl px-4 py-3 text-base font-semibold text-white"
          style={{ background: selected.color }}
        >
          {saving ? "送信中…" : "この場所に投稿する"}
        </button>
      </form>
    </div>
  );
}
