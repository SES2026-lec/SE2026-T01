import "server-only";
import Database from "better-sqlite3";
import path from "node:path";
import { mkdirSync } from "node:fs";
import type { DangerType, Report, ReportNotice } from "./reports";

type ReportRow = {
  id: string;
  lat: number;
  lng: number;
  type: DangerType;
  title: string;
  memo: string;
  created_at: string;
  updated_at: string;
  status: Report["status"];
  author_id: string;
};

const dataDirectory = path.join(process.cwd(), "data");
mkdirSync(dataDirectory, { recursive: true });
const db = new Database(path.join(dataDirectory, "park-app.sqlite"));
db.pragma("journal_mode = WAL");
db.exec(`
  CREATE TABLE IF NOT EXISTS reports (
    id TEXT PRIMARY KEY,
    lat REAL NOT NULL,
    lng REAL NOT NULL,
    type TEXT NOT NULL,
    title TEXT NOT NULL,
    memo TEXT NOT NULL DEFAULT '',
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL,
    status TEXT NOT NULL DEFAULT 'pending' CHECK(status IN ('pending', 'published', 'rejected')),
    author_id TEXT NOT NULL
  );
  CREATE TABLE IF NOT EXISTS notifications (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    report_id TEXT NOT NULL REFERENCES reports(id) ON DELETE CASCADE,
    author_id TEXT NOT NULL,
    message TEXT NOT NULL,
    created_at TEXT NOT NULL,
    read_at TEXT
  );
`);

function mapReport(row: ReportRow): Report {
  return {
    id: row.id,
    lat: row.lat,
    lng: row.lng,
    type: row.type,
    title: row.title,
    memo: row.memo,
    createdAt: row.created_at,
    updatedAt: row.updated_at,
    status: row.status,
    authorId: row.author_id,
  };
}

export function listPublicReports() {
  return (db.prepare("SELECT * FROM reports WHERE status = 'published' ORDER BY created_at DESC").all() as ReportRow[]).map(mapReport);
}

export function listUserReports(authorId: string) {
  return (db.prepare("SELECT * FROM reports WHERE author_id = ? ORDER BY created_at DESC").all(authorId) as ReportRow[]).map(mapReport);
}

export function listAdminReports() {
  return (db.prepare("SELECT * FROM reports ORDER BY CASE status WHEN 'pending' THEN 0 ELSE 1 END, created_at DESC").all() as ReportRow[]).map(mapReport);
}

export function createReport(report: Report & { authorId: string }) {
  const now = new Date().toISOString();
  db.prepare(`INSERT INTO reports (id, lat, lng, type, title, memo, created_at, updated_at, status, author_id)
    VALUES (@id, @lat, @lng, @type, @title, @memo, @createdAt, @createdAt, 'pending', @authorId)`).run({ ...report, createdAt: now });
}

export function updateReport(id: string, title: string, memo: string, status: "published" | "rejected") {
  const current = db.prepare("SELECT author_id FROM reports WHERE id = ?").get(id) as { author_id: string } | undefined;
  if (!current) return false;
  const now = new Date().toISOString();
  const message = status === "published"
    ? `投稿「${title}」が確認され、地図に公開されました。`
    : `投稿「${title}」は確認の結果、公開されませんでした。内容を見直して再投稿できます。`;
  const update = db.transaction(() => {
    db.prepare("UPDATE reports SET title = ?, memo = ?, status = ?, updated_at = ? WHERE id = ?").run(title, memo, status, now, id);
    db.prepare("INSERT INTO notifications (report_id, author_id, message, created_at) VALUES (?, ?, ?, ?)").run(id, current.author_id, message, now);
  });
  update();
  return true;
}

export function listNotifications(authorId: string) {
  return db.prepare("SELECT id, report_id AS reportId, message, created_at AS createdAt, read_at AS readAt FROM notifications WHERE author_id = ? ORDER BY id DESC").all(authorId) as ReportNotice[];
}

export function markNotificationsRead(authorId: string) {
  db.prepare("UPDATE notifications SET read_at = ? WHERE author_id = ? AND read_at IS NULL").run(new Date().toISOString(), authorId);
}
