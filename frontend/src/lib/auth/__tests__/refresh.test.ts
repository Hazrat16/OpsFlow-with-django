// @vitest-environment node
import { beforeEach, describe, expect, it, vi } from "vitest";

import { _resetRefreshCache, refreshTokens, RefreshUnavailable } from "../refresh";

const API = "http://api.test";

function okResponse(n: number) {
  return new Response(JSON.stringify({ access: `access-${n}`, refresh: `refresh-${n}` }), {
    status: 200,
  });
}

beforeEach(() => _resetRefreshCache());

describe("refreshTokens", () => {
  it("sends one request for a burst of parallel refreshes with the same token", async () => {
    let calls = 0;
    const fetchImpl = vi.fn(async () => okResponse(++calls));
    const results = await Promise.all(
      Array.from({ length: 5 }, () => refreshTokens(API, "old", 0, fetchImpl)),
    );
    expect(fetchImpl).toHaveBeenCalledTimes(1);
    expect(new Set(results.map((r) => r?.access))).toEqual(new Set(["access-1"]));
  });

  it("gives a late request with the old cookie the same new pair", async () => {
    const fetchImpl = vi.fn(async () => okResponse(1));
    await refreshTokens(API, "old", 0, fetchImpl);
    const late = await refreshTokens(API, "old", 20_000, fetchImpl);
    expect(late?.refresh).toBe("refresh-1");
    expect(fetchImpl).toHaveBeenCalledTimes(1);
  });

  it("forgets the result after 30 s", async () => {
    const fetchImpl = vi.fn(async () => okResponse(1));
    await refreshTokens(API, "old", 0, fetchImpl);
    await refreshTokens(API, "old", 31_000, fetchImpl);
    expect(fetchImpl).toHaveBeenCalledTimes(2);
  });

  it("returns null when Django rejects the token", async () => {
    const fetchImpl = vi.fn(async () => new Response("{}", { status: 401 }));
    expect(await refreshTokens(API, "revoked", 0, fetchImpl)).toBeNull();
  });

  it("throws (and doesn't remember) when Django is unreachable", async () => {
    const down = vi.fn(async () => {
      throw new TypeError("fetch failed");
    });
    await expect(refreshTokens(API, "t", 0, down)).rejects.toBeInstanceOf(RefreshUnavailable);
    const up = vi.fn(async () => okResponse(2));
    expect((await refreshTokens(API, "t", 1, up))?.access).toBe("access-2");
  });

  it("treats a 5xx as unavailable, not as a rejected token", async () => {
    const fetchImpl = vi.fn(async () => new Response("", { status: 502 }));
    await expect(refreshTokens(API, "t", 0, fetchImpl)).rejects.toBeInstanceOf(RefreshUnavailable);
  });
});
