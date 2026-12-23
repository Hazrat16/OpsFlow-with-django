// @vitest-environment node
import { describe, expect, it } from "vitest";

import { forwardedHeaders } from "../forwarding";

const h = (init: Record<string, string>) => new Headers(init);

describe("forwardedHeaders", () => {
  it("passes on the address our proxy saw (the last entry), not what the client wrote", () => {
    const out = forwardedHeaders(h({ "x-forwarded-for": "6.6.6.6, 203.0.113.9" }), true);
    expect(out["X-Forwarded-For"]).toBe("203.0.113.9");
  });

  it("forwards nothing about the IP when no trusted proxy is in front", () => {
    expect(forwardedHeaders(h({ "x-forwarded-for": "6.6.6.6" }), false)).toEqual({});
  });

  it("forwards a valid request id and drops anything else", () => {
    expect(forwardedHeaders(h({ "x-request-id": "abc123" }), false)).toEqual({ "X-Request-ID": "abc123" });
    expect(forwardedHeaders(h({ "x-request-id": "<script>" }), false)).toEqual({});
    expect(forwardedHeaders(h({ "x-request-id": "x".repeat(65) }), false)).toEqual({});
  });
});
