import "server-only";
import { createHmac, timingSafeEqual } from "node:crypto";
import type { NextRequest } from "next/server";

const COOKIE = "park-admin";
function token() {
  const password = process.env.ADMIN_PASSWORD;
  if (!password) return null;
  return createHmac("sha256", password).update("park-app-admin-session").digest("hex");
}

export function isAdmin(request: NextRequest) {
  const expected = token();
  const actual = request.cookies.get(COOKIE)?.value;
  return Boolean(expected && actual && actual.length === expected.length && timingSafeEqual(Buffer.from(actual), Buffer.from(expected)));
}

export function adminCookieValue() {
  return token();
}

export const adminCookieName = COOKIE;
