import { timingSafeEqual } from "node:crypto";
import { adminCookieName, adminCookieValue } from "../../../lib/admin-auth";

export async function POST(request: Request) {
  const expected = process.env.ADMIN_PASSWORD;
  if (!expected || expected.length < 12) return Response.json({ error: "ADMIN_PASSWORDに12文字以上の管理者パスワードを設定してください。" }, { status: 503 });
  let body: { password?: unknown };
  try { body = await request.json(); } catch { return Response.json({ error: "パスワードを入力してください。" }, { status: 400 }); }
  const supplied = typeof body.password === "string" ? body.password : "";
  const valid = supplied.length === expected.length && timingSafeEqual(Buffer.from(supplied), Buffer.from(expected));
  if (!valid) return Response.json({ error: "パスワードが違います。" }, { status: 401 });
  const value = adminCookieValue();
  if (!value) return Response.json({ error: "管理者設定を確認してください。" }, { status: 503 });
  const response = Response.json({ ok: true });
  response.headers.append("Set-Cookie", `${adminCookieName}=${value}; HttpOnly; SameSite=Strict; Path=/; Max-Age=28800${process.env.NODE_ENV === "production" ? "; Secure" : ""}`);
  return response;
}

export async function DELETE() {
  const response = Response.json({ ok: true });
  response.headers.append("Set-Cookie", `${adminCookieName}=; HttpOnly; SameSite=Strict; Path=/; Max-Age=0`);
  return response;
}
