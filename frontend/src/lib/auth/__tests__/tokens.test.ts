// @vitest-environment node
import { describe, expect, it } from "vitest";

import { fakeJwt } from "@/test/jwt";

import { isFresh, jwtExpiry, safeNextPath } from "../tokens";

describe("jwtExpiry / isFresh", () => {
  it("reads exp", () => {
    expect(jwtExpiry(fakeJwt(2000))).toBe(2000);
  });

  it("treats garbage as expired", () => {
    expect(jwtExpiry("not-a-jwt")).toBeNull();
    expect(isFresh("a.b.c", 0)).toBe(false);
    expect(isFresh(undefined, 0)).toBe(false);
  });

  it("refreshes 30 s early", () => {
    expect(isFresh(fakeJwt(1000), 969)).toBe(true);
    expect(isFresh(fakeJwt(1000), 971)).toBe(false);
  });
});

describe("safeNextPath", () => {
  it.each([
    ["/orgs/acme/incidents?status=triggered", "/orgs/acme/incidents?status=triggered"],
    ["//evil.example/phish", "/orgs"],
    ["/\\evil.example", "/orgs"],
    ["https://evil.example", "/orgs"],
    ["javascript:alert(1)", "/orgs"],
    [null, "/orgs"],
  ])("%s -> %s", (input, expected) => {
    expect(safeNextPath(input)).toBe(expected);
  });
});
