import type { NextRequest } from "next/server";
import { isAdmin } from "../../../lib/admin-auth";
import { updateReport } from "../../../lib/database";

export const runtime = "nodejs";

export async function PATCH(request: NextRequest, context: RouteContext<"/api/reports/[id]">) {
  if (!isAdmin(request)) return Response.json({ error: "管理者ログインが必要です。" }, { status: 401 });
  let body: Record<string, unknown>;
  try { body = await request.json(); } catch { return Response.json({ error: "入力内容を読み取れません。" }, { status: 400 }); }
  const { title, memo, status } = body;
  if (typeof title !== "string" || !title.trim() || title.length > 60 || typeof memo !== "string" || memo.length > 400 || (status !== "published" && status !== "rejected")) {
    return Response.json({ error: "タイトル、メモ、公開状態を確認してください。" }, { status: 400 });
  }
  const { id } = await context.params;
  if (!updateReport(id, title.trim(), memo.trim(), status)) return Response.json({ error: "投稿が見つかりません。" }, { status: 404 });
  return Response.json({ ok: true });
}
