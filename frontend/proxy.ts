import { NextRequest, NextResponse } from "next/server";

// Server-side gate: visitors without a session cookie only ever receive the login page, never an app or admin page.
// (This checks presence only; the backend verifies the signature, expiry, revocation and role on every API call.)
export function proxy(req: NextRequest) {
  if (!req.cookies.get("gv_session")) {
    const url = req.nextUrl.clone();
    url.pathname = "/login"; url.search = "";
    return NextResponse.redirect(url);
  }
  return NextResponse.next();
}
export const config = { matcher: ["/((?!login|api|_next|favicon.ico).*)"] };
