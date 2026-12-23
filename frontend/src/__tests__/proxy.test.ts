// @vitest-environment node
import { NextRequest } from "next/server";
import { beforeEach, describe, expect, it, vi } from "vitest";

import { _resetRefreshCache } from "@/lib/auth/refresh";
import { fakeJwt } from "@/test/jwt";
import { proxy } from "@/proxy";

const now = () => Math.floor(Date.now() / 1000);

function request(path: string, cookies: Record<string, string> = {}) {
  const req = new NextRequest(new URL(path, "http://localhost:3000"));
  for (const [k, v] of Object.entries(cookies)) req.cookies.set(k, v);
  return req;
}

function mockRefresh(response: () => Promise<Response> | Response) {
  return vi.spyOn(globalThis, "fetch").mockImplementation(async () => response());
}

beforeEach(() => _resetRefreshCache());

describe("routing", () => {
  it("sends a visitor without a session to /login, keeping where they were going", async () => {
    const res = await proxy(request("/orgs/acme/incidents?status=triggered"));
    const location = new URL(res.headers.get("location")!);
    expect(location.pathname).toBe("/login");
    expect(location.searchParams.get("next")).toBe("/orgs/acme/incidents?status=triggered");
  });

  it("lets a signed-in user through, with a CSP nonce", async () => {
    const res = await proxy(request("/orgs", { opsflow_access: fakeJwt(now() + 600) }));
    expect(res.headers.get("location")).toBeNull();
    const csp = res.headers.get("content-security-policy")!;
    expect(csp).toMatch(/script-src 'self' 'nonce-[A-Za-z0-9+/=]+' 'strict-dynamic'/);
    expect(csp).toContain("frame-ancestors 'none'");
  });

  it("sends a signed-in user away from /login", async () => {
    const res = await proxy(request("/login", { opsflow_access: fakeJwt(now() + 600) }));
    expect(new URL(res.headers.get("location")!).pathname).toBe("/orgs");
  });

  it("leaves public pages alone", async () => {
    const res = await proxy(request("/invitations/accept"));
    expect(res.headers.get("location")).toBeNull();
  });
});

describe("token refresh", () => {
  it("renews an expiring access token and hands the new one to this render", async () => {
    const fresh = fakeJwt(now() + 900);
    mockRefresh(() => new Response(JSON.stringify({ access: fresh, refresh: "r2" })));
    const res = await proxy(
      request("/orgs", { opsflow_access: fakeJwt(now() + 5), opsflow_refresh: "r1" }),
    );
    // browser gets the new cookies, httpOnly
    const setCookie = res.headers.getSetCookie().join("\n");
    expect(setCookie).toContain(`opsflow_access=${fresh}`);
    expect(setCookie).toContain("opsflow_refresh=r2");
    expect(setCookie.toLowerCase()).toContain("httponly");
    // ...and the page rendering now sees them (x-middleware-request-cookie)
    expect(res.headers.get("x-middleware-request-cookie")).toContain(`opsflow_access=${fresh}`);
  });

  it("logs out when Django rejects the refresh token", async () => {
    mockRefresh(() => new Response("{}", { status: 401 }));
    const res = await proxy(request("/orgs/acme", { opsflow_refresh: "revoked" }));
    expect(new URL(res.headers.get("location")!).pathname).toBe("/login");
    const setCookie = res.headers.getSetCookie().join("\n");
    expect(setCookie).toMatch(/opsflow_refresh=;/);
  });

  it("keeps the cookies when Django is unreachable", async () => {
    mockRefresh(() => Promise.reject(new TypeError("fetch failed")));
    const res = await proxy(request("/orgs", { opsflow_refresh: "still-good" }));
    expect(res.headers.getSetCookie()).toEqual([]);
  });

  it("sends the client's address with the refresh (it's throttled per IP)", async () => {
    vi.stubEnv("TRUST_PROXY", "true");
    const spy = mockRefresh(() => new Response(JSON.stringify({ access: fakeJwt(now() + 900), refresh: "r2" })));
    const req = request("/orgs", { opsflow_refresh: "r1" });
    req.headers.set("x-forwarded-for", "203.0.113.9");
    await proxy(req);
    const init = spy.mock.calls[0][1] as RequestInit;
    expect((init.headers as Record<string, string>)["X-Forwarded-For"]).toBe("203.0.113.9");
    vi.unstubAllEnvs();
  });

  it("doesn't refresh a fresh token", async () => {
    const spy = mockRefresh(() => new Response("{}"));
    await proxy(request("/orgs", { opsflow_access: fakeJwt(now() + 600), opsflow_refresh: "r" }));
    expect(spy).not.toHaveBeenCalled();
  });
});
