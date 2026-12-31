/** "Can the validator reach your miner?" (POST /api/reach). A miner's owner cannot see that from
 * their own machine, so this site looks once from outside, at the caller's own address only. */
import { request } from "node:http";
import { BlockList, isIPv4, isIPv6 } from "node:net";

export type Reach = "ok" | "refused" | "timeout" | "not_a_miner";

export const PROBE_TIMEOUT_MS = 5_000;
export const MAX_ANSWER_BYTES = 1024; // the miner's answer is 11 bytes

/** IPv4 blocks that are not a machine on the public internet (IANA special-purpose registry). */
const NOT_PUBLIC = new BlockList();
for (const [net, bits] of [
  ["0.0.0.0", 8],
  ["10.0.0.0", 8],
  ["100.64.0.0", 10], // shared by a provider's customers
  ["127.0.0.0", 8],
  ["169.254.0.0", 16], // link-local, and cloud metadata
  ["172.16.0.0", 12],
  ["192.0.0.0", 24],
  ["192.0.2.0", 24],
  ["192.88.99.0", 24],
  ["192.168.0.0", 16],
  ["198.18.0.0", 15],
  ["198.51.100.0", 24],
  ["203.0.113.0", 24],
  ["224.0.0.0", 4], // multicast
  ["240.0.0.0", 4], // reserved, and broadcast
] as const)
  NOT_PUBLIC.addSubnet(net, bits, "ipv4");

export function isPublicIPv4(ip: string): boolean {
  return isIPv4(ip) && !NOT_PUBLIC.check(ip, "ipv4");
}

/** The caller's address, or "" when there is none. Vercel writes this header itself and drops what
 * a client sent, so a caller cannot name someone else's address. Behind another host, check that
 * first: this address is the only one the site connects to. */
export function callerAddress(headers: Headers): string {
  const ip = (headers.get("x-forwarded-for") ?? "").split(",")[0]!.trim().replace(/^::ffff:(?=\d+\.)/i, "");
  return isIPv4(ip) || isIPv6(ip) ? ip : "";
}

/** One GET /health, over plain HTTP, straight to the address: no name lookup, no redirect followed,
 * no kept connection. node:http and not fetch, because fetch refuses some ports a miner may use. */
export function probeMiner(ip: string, port: number, timeoutMs = PROBE_TIMEOUT_MS): Promise<Reach> {
  return new Promise((resolve) => {
    let connected = false;
    const done = (r: Reach) => {
      clearTimeout(timer); // the whole exchange has one deadline, so a slow drip ends too
      req.destroy();
      resolve(r);
    };
    const req = request({ host: ip, port, path: "/health", agent: false, maxHeaderSize: 8192, headers: { "User-Agent": "ledgerline-reach" } }, (res) => {
      if (res.statusCode !== 200) return done("not_a_miner");
      const parts: Buffer[] = [];
      let size = 0;
      res.on("data", (part: Buffer) => {
        size += part.length;
        if (size > MAX_ANSWER_BYTES) return done("not_a_miner");
        parts.push(part);
      });
      res.on("end", () => done(isHealth(Buffer.concat(parts).toString("utf8")) ? "ok" : "not_a_miner"));
      res.on("error", () => done("not_a_miner"));
    });
    const timer = setTimeout(() => done("timeout"), timeoutMs);
    req.on("socket", (s) => s.on("connect", () => (connected = true)));
    // Before the connection: closed, or a firewall that says no ("host unreachable"). After it:
    // something is there, and it does not speak HTTP or hung up.
    req.on("error", (e: NodeJS.ErrnoException) => done(connected ? "not_a_miner" : e.code === "ETIMEDOUT" ? "timeout" : "refused"));
    req.end();
  });
}

function isHealth(text: string): boolean {
  try {
    return (JSON.parse(text) as { ok?: unknown } | null)?.ok === true;
  } catch {
    return false;
  }
}
