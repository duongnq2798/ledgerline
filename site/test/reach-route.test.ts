import { createServer, type RequestListener, type Server } from "node:http";
import { createServer as createTcp, type AddressInfo, type Server as TcpServer } from "node:net";
import { afterEach, beforeEach, describe, expect, it, vi, type MockInstance } from "vitest";
import { maxDuration, POST } from "@/app/api/reach/route";
import * as reach from "@/lib/reach";

const { callerAddress, isPublicIPv4, MAX_ANSWER_BYTES, PROBE_TIMEOUT_MS, probeMiner } = reach;

const PUBLIC = "8.8.4.4"; // never contacted: the route's tests replace the probe
const open: (Server | TcpServer)[] = [];
afterEach(() => {
  for (const s of open.splice(0)) {
    s.close();
    if ("closeAllConnections" in s) s.closeAllConnections();
  }
});
const listen = async <T extends Server | TcpServer>(s: T): Promise<number> => {
  open.push(s);
  await new Promise<void>((done) => s.listen(0, "127.0.0.1", done));
  return (s.address() as AddressInfo).port;
};
const web = (f: RequestListener) => listen(createServer(f));

describe("the addresses the check may connect to", () => {
  it("takes a public IPv4 address", () => {
    for (const ip of ["8.8.4.4", "1.1.1.1", "77.216.230.5", "172.15.0.1", "172.32.0.1", "100.63.0.1", "100.128.0.1", "223.255.255.254"])
      expect([ip, isPublicIPv4(ip)]).toEqual([ip, true]);
  });

  it("refuses private, reserved and special addresses, and anything that is not plain IPv4", () => {
    for (const ip of [
      "0.0.0.0", "10.0.0.1", "100.64.0.1", "100.127.255.255", "127.0.0.1", "127.255.255.254", "169.254.169.254",
      "172.16.0.1", "172.31.255.255", "192.0.0.1", "192.0.2.1", "192.88.99.1", "192.168.1.1", "198.18.0.1",
      "198.19.255.255", "198.51.100.7", "203.0.113.9", "224.0.0.1", "239.1.1.1", "240.0.0.1", "255.255.255.255",
      "", "localhost", "example.com", "8.8.4", "8.8.4.4:80", "010.0.0.1", "0x7f000001", "2130706433", "::1", "2001:4860:4860::8888",
    ])
      expect([ip, isPublicIPv4(ip)]).toEqual([ip, false]);
  });

  it("reads the caller from the header the host sets, and IPv4 written as IPv6", () => {
    const from = (v?: string) => callerAddress(new Headers(v === undefined ? {} : { "x-forwarded-for": v }));
    expect(from(PUBLIC)).toBe(PUBLIC);
    expect(from(` ${PUBLIC} , 10.0.0.1`)).toBe(PUBLIC);
    expect(from(`::ffff:${PUBLIC}`)).toBe(PUBLIC);
    expect(from("2001:db8::1")).toBe("2001:db8::1");
    expect(from("<script>")).toBe("");
    expect(from()).toBe("");
  });
});

describe("the check itself", () => {
  it("asks for /health and takes only the miner's own answer", async () => {
    const seen: unknown[] = [];
    const port = await web((req, res) => {
      seen.push([req.method, req.url]);
      res.setHeader("content-type", "application/json").end('{"ok":true}');
    });
    expect(await probeMiner("127.0.0.1", port)).toBe("ok");
    expect(seen).toEqual([["GET", "/health"]]);
  });

  it("calls every other answer not a miner, and follows no redirect", async () => {
    let followed = 0;
    const target = await web((_req, res) => {
      followed += 1;
      res.end('{"ok":true}');
    });
    const answers: RequestListener[] = [
      (_q, r) => r.writeHead(302, { location: `http://127.0.0.1:${target}/health` }).end('{"ok":true}'),
      (_q, r) => r.writeHead(404).end('{"ok":true}'),
      (_q, r) => r.writeHead(500).end('{"ok":true}'),
      (_q, r) => r.end("<html>router login</html>"),
      (_q, r) => r.end('{"ok":false}'),
      (_q, r) => r.end("null"),
      (_q, r) => r.end(`{"ok":true,"x":"${"a".repeat(MAX_ANSWER_BYTES)}"}`),
      (q) => q.socket.destroy(),
    ];
    for (const [k, f] of answers.entries()) expect([k, await probeMiner("127.0.0.1", await web(f))]).toEqual([k, "not_a_miner"]);
    const ssh = await listen(createTcp((c) => c.on("error", () => {}).end("SSH-2.0-OpenSSH_9.6\r\n")));
    expect(await probeMiner("127.0.0.1", ssh)).toBe("not_a_miner");
    expect(followed).toBe(0);
  });

  it("says refused when nothing listens", async () => {
    const port = await web(() => {});
    await new Promise((done) => open.pop()!.close(done));
    expect(await probeMiner("127.0.0.1", port)).toBe("refused");
  });

  it("gives up on time, also when the answer drips", async () => {
    const silent = await web(() => {});
    const drip = await web((_req, res) => {
      const t = setInterval(() => res.write(" "), 20);
      res.on("close", () => clearInterval(t));
    });
    for (const port of [silent, drip]) {
      const t0 = performance.now();
      expect(await probeMiner("127.0.0.1", port, 200)).toBe("timeout");
      expect(performance.now() - t0).toBeLessThan(2000);
    }
    expect(PROBE_TIMEOUT_MS).toBe(5000);
    expect(maxDuration).toBeGreaterThan(PROBE_TIMEOUT_MS / 1000);
  });
});

describe("POST /api/reach", () => {
  let probe: MockInstance<typeof reach.probeMiner>;
  beforeEach(() => {
    probe = vi.spyOn(reach, "probeMiner").mockResolvedValue("ok");
  });
  afterEach(() => probe.mockRestore());

  const ask = (body: BodyInit | null, headers: Record<string, string> = {}) =>
    POST(new Request("https://site/api/reach", { method: "POST", body, headers: { "x-forwarded-for": PUBLIC, ...headers } }));
  const answer = async (r: Response) => [r.status, await r.json()];

  it("checks the caller's own address, whatever else the body names", async () => {
    const r = await ask(JSON.stringify({ port: 8091, ip: "1.1.1.1", host: "1.1.1.1" }));
    expect(r.headers.get("cache-control")).toBe("no-store");
    expect(await answer(r)).toEqual([200, { ip: PUBLIC, ok: true }]);
    expect(probe.mock.calls).toEqual([[PUBLIC, 8091]]);
  });

  it("gives the reason when it cannot reach a miner there", async () => {
    for (const reason of ["refused", "timeout", "not_a_miner"] as const) {
      probe.mockResolvedValueOnce(reason);
      expect(await answer(await ask('{"port":8091}'))).toEqual([200, { ip: PUBLIC, ok: false, reason }]);
    }
  });

  it("connects to no private, reserved or IPv6 address", async () => {
    for (const ip of ["127.0.0.1", "10.0.0.5", "169.254.169.254", "2001:db8::1", "::ffff:10.0.0.5"])
      expect(await answer(await ask('{"port":8091}', { "x-forwarded-for": ip }))).toEqual([
        200,
        { ip: ip.replace("::ffff:", ""), ok: false, reason: "unsupported_address" },
      ]);
    expect(probe).not.toHaveBeenCalled();
  });

  it("refuses a bad port, a bad body and another site's page", async () => {
    for (const body of ['{"port":1023}', '{"port":65536}', '{"port":80}', '{"port":"8091"}', '{"port":8091.5}', "{}", "[]", "null", "8091", "port=8091", "", `{"port":8091,"x":"${"a".repeat(2000)}"}`])
      expect([body.slice(0, 20), (await ask(body)).status]).toEqual([body.slice(0, 20), 400]);
    expect((await ask(null)).status).toBe(400);
    expect((await ask('{"port":8091}', { "sec-fetch-site": "cross-site" })).status).toBe(403);
    expect(probe).not.toHaveBeenCalled();
    for (const port of [1024, 65535]) expect((await ask(JSON.stringify({ port }))).status).toBe(200);
  });
});
