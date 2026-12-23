// @vitest-environment node
import { afterEach, describe, expect, it, vi } from "vitest";

import { unwrapRequest } from "../server";

afterEach(() => vi.unstubAllGlobals());

describe("unwrapRequest", () => {
  it("calls fetch with a URL and a buffered body, never a Request", async () => {
    const fetchMock = vi.fn(async () => new Response("{}"));
    vi.stubGlobal("fetch", fetchMock);
    const request = new Request("http://api.test/api/v1/orgs/", {
      method: "POST",
      headers: { "Content-Type": "application/json", Authorization: "Bearer t" },
      body: JSON.stringify({ name: "Acme" }),
    });

    await unwrapRequest(request);

    const [url, init] = fetchMock.mock.calls[0] as unknown as [string, RequestInit];
    expect(url).toBe("http://api.test/api/v1/orgs/");
    expect(init.method).toBe("POST");
    expect(new TextDecoder().decode(init.body as ArrayBuffer)).toBe('{"name":"Acme"}');
    expect(new Headers(init.headers).get("authorization")).toBe("Bearer t");
    expect(init.cache).toBe("no-store");
  });

  it("sends no body for a GET", async () => {
    const fetchMock = vi.fn(async () => new Response("{}"));
    vi.stubGlobal("fetch", fetchMock);

    await unwrapRequest(new Request("http://api.test/api/v1/me/"));

    const [, init] = fetchMock.mock.calls[0] as unknown as [string, RequestInit];
    expect(init.method).toBe("GET");
    expect(init.body).toBeUndefined();
  });
});
