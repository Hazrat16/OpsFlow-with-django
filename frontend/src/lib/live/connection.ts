// The browser side of live updates (F4), without React, so it can be tested
// with a fake socket and fake timers.
//
//   connect: get a one-time URL (ticket) -> open the socket
//   message: tell the page something changed (it re-fetches; debounced)
//   close 4403: the user lost access (removed / deactivated): stop
//   any other close: reconnect with exponential backoff + jitter, and
//   refresh once reconnected (events sent while we were away are lost)

export type LiveStatus = "connecting" | "live" | "offline" | "revoked";

export type SocketLike = Pick<WebSocket, "onopen" | "onmessage" | "onclose" | "close">;

export type LiveDeps = {
  getUrl: () => Promise<{ url: string } | { error: string; code: string }>;
  openSocket: (url: string) => SocketLike;
  onChange: () => void; // something changed: re-fetch
  onStatus: (status: LiveStatus) => void;
  random?: () => number;
  setTimer?: (fn: () => void, ms: number) => unknown;
  clearTimer?: (id: unknown) => void;
};

export const REVOKED = 4403;
const BASE_DELAY = 1000;
const MAX_DELAY = 30_000;
const DEBOUNCE_MS = 250;

export class LiveConnection {
  private socket: SocketLike | null = null;
  private attempt = 0;
  private stopped = false;
  private retryTimer: unknown = null;
  private debounceTimer: unknown = null;
  private hadConnection = false;
  private readonly setTimer: NonNullable<LiveDeps["setTimer"]>;
  private readonly clearTimer: NonNullable<LiveDeps["clearTimer"]>;
  private readonly random: () => number;

  constructor(private readonly deps: LiveDeps) {
    this.setTimer = deps.setTimer ?? ((fn, ms) => setTimeout(fn, ms));
    this.clearTimer = deps.clearTimer ?? ((id) => clearTimeout(id as ReturnType<typeof setTimeout>));
    this.random = deps.random ?? Math.random;
  }

  start() {
    this.stopped = false;
    void this.connect();
  }

  stop() {
    this.stopped = true;
    this.clearTimer(this.retryTimer);
    this.clearTimer(this.debounceTimer);
    const socket = this.socket;
    this.socket = null;
    socket?.close(1000);
  }

  /** Back online / tab visible again: don't wait for the backoff timer. */
  retryNow() {
    if (this.stopped || this.socket) return;
    this.clearTimer(this.retryTimer);
    this.attempt = 0;
    void this.connect();
  }

  /** Delay before reconnect attempt n (0-based): 1s, 2s, 4s... <= 30s, ±20%. */
  static backoff(attempt: number, random: number) {
    const base = Math.min(MAX_DELAY, BASE_DELAY * 2 ** attempt);
    return Math.round(base * (0.8 + 0.4 * random));
  }

  private async connect() {
    if (this.stopped) return;
    this.deps.onStatus("connecting");
    let target: Awaited<ReturnType<LiveDeps["getUrl"]>>;
    try {
      target = await this.deps.getUrl();
    } catch {
      return this.scheduleRetry();
    }
    if (this.stopped) return;
    if ("error" in target) {
      // 404/403: not (or no longer) a member of this org.
      if (target.code === "not_found" || target.code === "permission_denied") return this.revoke();
      return this.scheduleRetry();
    }
    const socket = this.deps.openSocket(target.url);
    this.socket = socket;
    socket.onopen = () => {
      this.attempt = 0;
      this.deps.onStatus("live");
      if (this.hadConnection) this.deps.onChange(); // catch up on what we missed
      this.hadConnection = true;
    };
    socket.onmessage = (event) => {
      if (typeof event.data !== "string") return;
      try {
        if (JSON.parse(event.data).type === "incident.event") this.changed();
      } catch {
        /* not ours */
      }
    };
    socket.onclose = (event) => {
      if (this.socket !== socket) return; // an old socket we replaced or stopped
      this.socket = null;
      if (event.code === REVOKED) return this.revoke();
      this.scheduleRetry();
    };
  }

  private changed() {
    this.clearTimer(this.debounceTimer);
    this.debounceTimer = this.setTimer(() => this.deps.onChange(), DEBOUNCE_MS);
  }

  private revoke() {
    this.stopped = true;
    this.deps.onStatus("revoked");
  }

  private scheduleRetry() {
    if (this.stopped) return;
    this.deps.onStatus("offline");
    const delay = LiveConnection.backoff(this.attempt, this.random());
    this.attempt += 1;
    this.retryTimer = this.setTimer(() => void this.connect(), delay);
  }
}
