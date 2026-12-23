import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import { LiveConnection, REVOKED, type LiveDeps, type LiveStatus, type SocketLike } from "../connection";

class FakeSocket {
  onopen: SocketLike["onopen"] = null;
  onmessage: SocketLike["onmessage"] = null;
  onclose: SocketLike["onclose"] = null;
  closed: number | null = null;
  constructor(readonly url: string) {}
  close(code = 1000) {
    this.closed = code;
  }
  open() {
    this.onopen?.call(this as never, new Event("open"));
  }
  send(data: unknown) {
    this.onmessage?.call(this as never, new MessageEvent("message", { data: JSON.stringify(data) }));
  }
  drop(code = 1006) {
    this.onclose?.call(this as never, new CloseEvent("close", { code }));
  }
}

let sockets: FakeSocket[];
let statuses: LiveStatus[];
let changes: number;
let urls: number;

function make(overrides: Partial<LiveDeps> = {}) {
  return new LiveConnection({
    getUrl: async () => ({ url: `ws://x/ws/orgs/acme/?ticket=t${++urls}` }),
    openSocket: (url) => {
      const s = new FakeSocket(url);
      sockets.push(s);
      return s as unknown as SocketLike;
    },
    onChange: () => changes++,
    onStatus: (s) => statuses.push(s),
    random: () => 0.5, // no jitter: exact delays
    ...overrides,
  });
}

beforeEach(() => {
  vi.useFakeTimers();
  sockets = [];
  statuses = [];
  changes = 0;
  urls = 0;
});
afterEach(() => vi.useRealTimers());

const flush = () => vi.advanceTimersByTimeAsync(0);

describe("LiveConnection", () => {
  it("connects with a fresh ticket and reports live", async () => {
    make().start();
    await flush();
    sockets[0].open();
    expect(sockets[0].url).toBe("ws://x/ws/orgs/acme/?ticket=t1");
    expect(statuses).toEqual(["connecting", "live"]);
  });

  it("refreshes once for a burst of events (debounced)", async () => {
    make().start();
    await flush();
    sockets[0].open();
    for (let i = 0; i < 5; i++) sockets[0].send({ type: "incident.event" });
    await vi.advanceTimersByTimeAsync(300);
    expect(changes).toBe(1);
  });

  it("ignores messages that aren't incident events", async () => {
    make().start();
    await flush();
    sockets[0].open();
    sockets[0].send({ type: "something.else" });
    sockets[0].onmessage?.call(sockets[0] as never, new MessageEvent("message", { data: "not json" }));
    await vi.advanceTimersByTimeAsync(300);
    expect(changes).toBe(0);
  });

  it("reconnects with backoff, a new ticket each time, and catches up once back", async () => {
    make().start();
    await flush();
    sockets[0].open();
    sockets[0].drop();
    expect(statuses.at(-1)).toBe("offline");
    await vi.advanceTimersByTimeAsync(999);
    expect(sockets).toHaveLength(1);
    await vi.advanceTimersByTimeAsync(1);
    expect(sockets).toHaveLength(2);
    expect(sockets[1].url).toContain("ticket=t2"); // tickets are single-use
    sockets[1].drop(); // second failure: waits 2 s
    await vi.advanceTimersByTimeAsync(1999);
    expect(sockets).toHaveLength(2);
    await vi.advanceTimersByTimeAsync(1);
    sockets[2].open();
    expect(changes).toBe(1); // re-fetch: events during the gap were missed
  });

  it("stops for good when access is revoked (4403)", async () => {
    make().start();
    await flush();
    sockets[0].open();
    sockets[0].drop(REVOKED);
    await vi.advanceTimersByTimeAsync(60_000);
    expect(sockets).toHaveLength(1);
    expect(statuses.at(-1)).toBe("revoked");
  });

  it("treats a 404 for the ticket as revoked (no longer a member)", async () => {
    make({ getUrl: async () => ({ error: "Not found.", code: "not_found" }) }).start();
    await vi.advanceTimersByTimeAsync(60_000);
    expect(statuses).toEqual(["connecting", "revoked"]);
  });

  it("retries when the ticket request fails for other reasons (throttled, down)", async () => {
    let calls = 0;
    make({
      getUrl: async () => (++calls === 1 ? { error: "Slow down.", code: "throttled" } : { url: "ws://x/?ticket=ok" }),
    }).start();
    await vi.advanceTimersByTimeAsync(1000);
    expect(sockets).toHaveLength(1);
  });

  it("stop() closes the socket and cancels a pending retry", async () => {
    const live = make();
    live.start();
    await flush();
    sockets[0].drop();
    live.stop();
    await vi.advanceTimersByTimeAsync(60_000);
    expect(sockets).toHaveLength(1);
  });

  it("retryNow() skips the backoff wait", async () => {
    const live = make();
    live.start();
    await flush();
    sockets[0].drop();
    live.retryNow();
    await flush();
    expect(sockets).toHaveLength(2);
  });

  it("backoff doubles, caps at 30 s, with ±20% jitter", () => {
    expect([0, 1, 2, 3].map((n) => LiveConnection.backoff(n, 0.5))).toEqual([1000, 2000, 4000, 8000]);
    expect(LiveConnection.backoff(20, 0.5)).toBe(30_000);
    expect(LiveConnection.backoff(0, 0)).toBe(800);
    expect(LiveConnection.backoff(0, 1)).toBe(1200);
  });
});
