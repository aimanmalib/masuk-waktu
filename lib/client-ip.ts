// Who is asking, for the rate limit. Pure: the Cloudflare ranges come in as an argument (data/cloudflare-ips.json).
//
// Traefik in front of the site does not trust incoming X-Forwarded-For: it sets X-Real-Ip to the address that
// connected to it. Behind Cloudflare that address is an edge node shared by many visitors, and Cloudflare sends the
// visitor in cf-connecting-ip. Anyone calling the origin directly can send that header too, so it counts only when
// the connecting address is a Cloudflare one.

export type Ranges = { v4: string[]; v6: string[] };

function v4(ip: string): number | null {
  const parts = ip.split(".").map(Number);
  if (parts.length !== 4 || parts.some((n) => !Number.isInteger(n) || n < 0 || n > 255)) return null;
  return parts.reduce((total, n) => total * 256 + n, 0);
}

function v6(ip: string): bigint | null {
  if (!/^[0-9a-f:]+$/i.test(ip) || ip.split("::").length > 2) return null;
  const [head, tail] = ip.includes("::") ? ip.split("::") : [ip, undefined];
  const left = head ? head.split(":") : [];
  const right = tail ? tail.split(":") : [];
  const missing = 8 - left.length - right.length;
  if (missing < 0 || (tail === undefined && missing !== 0)) return null;
  const groups = [...left, ...Array(missing).fill("0"), ...right];
  if (groups.some((g) => g.length === 0 || g.length > 4)) return null;
  return groups.reduce((total, g) => (total << 16n) + BigInt(parseInt(g, 16)), 0n);
}

export function inRange(ip: string, cidr: string): boolean {
  const [net, size] = cidr.split("/");
  const bits = Number(size);
  if (net.includes(":")) {
    const a = v6(ip), b = v6(net);
    if (a === null || b === null) return false;
    const shift = BigInt(128 - bits);
    return a >> shift === b >> shift;
  }
  const a = v4(ip), b = v4(net);
  if (a === null || b === null) return false;
  const scale = 2 ** (32 - bits);
  return Math.floor(a / scale) === Math.floor(b / scale);
}

export function isCloudflare(ip: string, ranges: Ranges): boolean {
  const bare = ip.toLowerCase().startsWith("::ffff:") && ip.includes(".") ? ip.slice(7) : ip;
  return (bare.includes(":") ? ranges.v6 : ranges.v4).some((cidr) => inRange(bare, cidr));
}

/** The visitor's address: cf-connecting-ip when the connecting peer is Cloudflare, otherwise the peer itself. */
export function clientIp(headers: Headers, ranges: Ranges): string {
  const forwarded = headers.get("x-forwarded-for")?.split(",").map((hop) => hop.trim()).filter(Boolean) ?? [];
  const peer = headers.get("x-real-ip")?.trim() || forwarded.at(-1) || "unknown";
  const visitor = headers.get("cf-connecting-ip")?.trim();
  return visitor && isCloudflare(peer, ranges) ? visitor : peer;
}
