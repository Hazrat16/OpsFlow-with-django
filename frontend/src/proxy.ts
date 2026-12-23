// Runs before every page request and Server Action (Next.js 16 "proxy",
// formerly middleware). Three jobs:
//   1. keep the session alive: refresh the access token when it's about to
//      expire (Server Components can read cookies but not set them);
//   2. optimistic routing: no session -> /login, session -> away from /login.
//      Not the security boundary: Django checks every request (ADR F-001);
//   3. a Content-Security-Policy with a per-request nonce.

import { NextResponse, type NextRequest } from "next/server";

import { refreshTokens, RefreshUnavailable } from "@/lib/auth/refresh";
import {
  ACCESS_COOKIE,
  REFRESH_COOKIE,
  cookieOptions,
  isFresh,
  type TokenPair,
} from "@/lib/auth/tokens";
import { API_URL, WS_PUBLIC_URL } from "@/lib/config";
import { forwardedHeaders } from "@/lib/forwarding";
import { buildCsp, newNonce } from "@/lib/security/csp";

const PROTECTED = ["/orgs", "/account"];
const GUEST_ONLY = ["/login", "/register"];

const matches = (pathname: string, prefixes: string[]) =>
  prefixes.some((p) => pathname === p || pathname.startsWith(`${p}/`));

export async function proxy(request: NextRequest) {
  const { pathname, search } = request.nextUrl;
  const access = request.cookies.get(ACCESS_COOKIE)?.value;
  const refresh = request.cookies.get(REFRESH_COOKIE)?.value;

  let signedIn = isFresh(access, Date.now() / 1000);
  let renewed: TokenPair | null = null;
  let rejected = false; // Django said the refresh token is invalid

  if (!signedIn && refresh) {
    try {
      // Refresh is throttled per IP like login: say whose request this is.
      renewed = await refreshTokens(API_URL, refresh, Date.now(), fetch, forwardedHeaders(request.headers));
      rejected = renewed === null;
    } catch (error) {
      if (!(error instanceof RefreshUnavailable)) throw error;
      // Django is unreachable: that says nothing about the token. Keep the
      // cookies (logging everyone out during an outage helps no one); a
      // protected page then redirects to /login for now, and the session
      // works again once Django is back.
    }
    if (renewed) {
      signedIn = true;
      // So the Server Components rendering *this* request see the new token.
      request.cookies.set(ACCESS_COOKIE, renewed.access);
      request.cookies.set(REFRESH_COOKIE, renewed.refresh);
    }
  }

  let response: NextResponse;
  if (matches(pathname, PROTECTED) && !signedIn) {
    const login = new URL("/login", request.url);
    login.searchParams.set("next", pathname + search);
    response = NextResponse.redirect(login);
  } else if (matches(pathname, GUEST_ONLY) && signedIn) {
    response = NextResponse.redirect(new URL("/orgs", request.url));
  } else {
    const nonce = newNonce();
    const csp = buildCsp(nonce, {
      dev: process.env.NODE_ENV === "development",
      wsOrigin: new URL(WS_PUBLIC_URL.replace(/^ws/, "http")).origin.replace(/^http/, "ws"),
    });
    const headers = new Headers(request.headers);
    headers.set("x-nonce", nonce);
    headers.set("Content-Security-Policy", csp);
    response = NextResponse.next({ request: { headers } });
    response.headers.set("Content-Security-Policy", csp);
  }

  if (renewed) {
    response.cookies.set(ACCESS_COOKIE, renewed.access, cookieOptions(renewed.access));
    response.cookies.set(REFRESH_COOKIE, renewed.refresh, cookieOptions(renewed.refresh));
  } else if (rejected) {
    response.cookies.delete(ACCESS_COOKIE);
    response.cookies.delete(REFRESH_COOKIE);
  }
  return response;
}

export const config = {
  // Pages and Server Actions; not static files.
  matcher: ["/((?!_next/static|_next/image|favicon.ico|.*\\.(?:svg|png|jpg|ico|txt)$).*)"],
};
