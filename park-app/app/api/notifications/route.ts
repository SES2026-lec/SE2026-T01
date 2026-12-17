import { listNotifications, markNotificationsRead } from "../../lib/database";

export const runtime = "nodejs";

export async function GET(request: Request) {
  const authorId = new URL(request.url).searchParams.get("authorId") ?? "";
  if (!/^[\w-]{20,80}$/.test(authorId)) return Response.json({ error: "利用者IDが不正です。" }, { status: 400 });
  return Response.json({ notifications: listNotifications(authorId) });
}

export async function PATCH(request: Request) {
  let body: { authorId?: unknown };
  try { body = await request.json(); } catch { return Response.json({ error: "入力内容を読み取れません。" }, { status: 400 }); }
  if (typeof body.authorId !== "string" || !/^[\w-]{20,80}$/.test(body.authorId)) return Response.json({ error: "利用者IDが不正です。" }, { status: 400 });
  markNotificationsRead(body.authorId);
  return Response.json({ ok: true });
}
