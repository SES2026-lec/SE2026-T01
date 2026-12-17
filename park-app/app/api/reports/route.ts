import { randomUUID } from "node:crypto";
import { DANGER_TYPES, type DangerType } from "../../lib/reports";
import { createReport, listAdminReports, listPublicReports } from "../../lib/database";
import { isAdmin } from "../../lib/admin-auth";
import type { NextRequest } from "next/server";

export const runtime = "nodejs";

export async function GET(request: NextRequest) {
  if (isAdmin(request)) return Response.json({ reports: listAdminReports() });
  return Response.json({ reports: listPublicReports() });
}

export async function POST(request: Request) {
  let body: Record<string, unknown>;
  try { body = await request.json(); } catch { return Response.json({ error: "入力内容を読み取れません。" }, { status: 400 }); }
  const { lat, lng, type, title, memo, authorId } = body;
  if (typeof lat !== "number" || typeof lng !== "number" || lat < -90 || lat > 90 || lng < -180 || lng > 180 ||
      typeof type !== "string" || !DANGER_TYPES.some((item) => item.id === type) ||
      typeof title !== "string" || !title.trim() || title.length > 60 ||
      typeof memo !== "string" || memo.length > 400 || typeof authorId !== "string" || !/^[\w-]{20,80}$/.test(authorId)) {
    return Response.json({ error: "入力内容を確認してください。" }, { status: 400 });
  }
  const report = { id: randomUUID(), lat, lng, type: type as DangerType, title: title.trim(), memo: memo.trim(), createdAt: new Date().toISOString(), authorId };
  try { createReport(report); } catch { return Response.json({ error: "投稿を保存できませんでした。" }, { status: 500 }); }
  return Response.json({ report: { ...report, status: "pending" } }, { status: 201 });
}
