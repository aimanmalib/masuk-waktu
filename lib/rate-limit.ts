// A sliding window per key, in memory: one web container serves the site, so one process sees every request.

export class SlidingWindow {
  private hits = new Map<string, number[]>();
  private readonly max: number;
  private readonly windowMs: number;
  private readonly maxKeys: number;

  // plain fields, not parameter properties: the unit tests load this file with Node's type stripping
  constructor(max: number, windowMs: number, maxKeys = 10_000) {
    this.max = max;
    this.windowMs = windowMs;
    this.maxKeys = maxKeys;
  }

  /** Counts one request. Returns null when it may go ahead, else the whole seconds until the oldest hit expires. */
  hit(key: string, now = Date.now()): number | null {
    if (this.hits.size > this.maxKeys) this.sweep(now);
    const recent = (this.hits.get(key) ?? []).filter((at) => at > now - this.windowMs);
    if (recent.length >= this.max) {
      this.hits.set(key, recent);
      return Math.max(1, Math.ceil((recent[0] + this.windowMs - now) / 1000));
    }
    recent.push(now);
    this.hits.set(key, recent);
    return null;
  }

  private sweep(now: number) {
    for (const [key, times] of this.hits) if (times[times.length - 1] <= now - this.windowMs) this.hits.delete(key);
  }
}
