import type { Metadata } from "next";
import { AsOf } from "@/components/AsOf";
import { CommandBlock } from "@/components/CommandBlock";
import { LedgerTable } from "@/components/LedgerTable";
import { PageHead } from "@/components/PageHead";
import { SiteFooter } from "@/components/SiteFooter";
import { SiteHeader } from "@/components/SiteHeader";
import facts from "@/content/gateway.json";
import example from "@/content/receipt-example.json";
import recorded from "@/content/recorded-call.json";
import notice from "@/components/Notice.module.css";
import { getGateway } from "@/lib/vps";

export const revalidate = 60;
export const metadata: Metadata = { title: "Try an extraction" };

const MiB = 1024 * 1024;

/** What is true of content/recorded-call.json, which is the gateway's answer byte for byte. */
const RECORDED_CAPTION =
  `A recorded call: the gateway's answer, pretty-printed. Recorded 2026-12-11 17:42 UTC from the public gateway: POST /v1/extract?schema_id=receipt.v1 with an API key. The upload was a generated receipt, not a real person's document (sha256 ${recorded.upload.sha256}). Request ${recorded.served_by.request_id}, served by uid 11. Its latency, 0.011 s, was answered from the miner's 30-minute memory because an identical image had just been sent; that miner's median latency in the published logs is 4.8 s (accuracy.miner.median_latency_s).`;

export default async function TryPage() {
  const gw = await getGateway();
  const host = gw.state === "not-open" ? "http://HOST:8101" : gw.url;
  const curl = [
    'curl -H "Authorization: Bearer $KEY" -H "Content-Type: image/jpeg" \\',
    "  --data-binary @photo.jpg \\",
    `  "${host}/v1/extract?schema_id=receipt.v1"`,
  ].join("\n");
  const d = facts.defaults;
  return (
    <>
      <SiteHeader current="try" />
      <main id="main" className="wrap">
        <PageHead title="Try an extraction">
          Send a photo or a one-page PDF of a receipt or invoice and get its fields back as JSON, read
          by one of the subnet operator&apos;s own miners.
        </PageHead>

        <section className="section" aria-labelledby="status">
          <h2 id="status" className="visually-hidden">
            Gateway status
          </h2>
          {gw.state === "open" ? (
            <div className={notice.notice}>
              <p>
                The gateway is open: {gw.health.budgetLeftToday} miner calls left today. A retry on a
                second miner is a second call.
              </p>
              <p className="small muted">
                From <code>{gw.url}/health</code>, <AsOf at={gw.fetchedAt} />
              </p>
              <p>
                <a href={`${gw.url}/`}>Open the upload page</a>. It is plain HTTP on the validator&apos;s
                server, so your file crosses the network unencrypted.
              </p>
            </div>
          ) : gw.state === "not-open" ? (
            <div className={notice.notice} role="status">
              <p className={notice.title}>The public endpoint is not open yet</p>
              <p className="small">
                There is no upload page to link to yet. This page describes the API it will serve, with
                the limits already in its code.
              </p>
            </div>
          ) : (
            <div className={notice.notice} role="status">
              <p className={notice.title}>
                {gw.state === "failing" ? "The gateway's health check failed" : "The gateway is not answering"}
              </p>
              <p className="small">
                <code>{gw.url}/health</code>: {gw.reason},{" "}
                <AsOf at={gw.fetchedAt} verb={gw.state === "unreachable" && gw.stale ? "last read" : "checked"} />
              </p>
              <p className="small">There is no link to the upload page while its health check does not pass. Try again later.</p>
            </div>
          )}
          <p className="small">
            <strong className="banner">{facts.banner}</strong>
          </p>
        </section>

        <section className="section" aria-labelledby="api">
          <h2 id="api">The API</h2>
          <p className="muted">
            <code>POST /v1/extract?schema_id=…</code> with the file as the raw request body, its type in{" "}
            <code>Content-Type</code> and an API key in <code>Authorization: Bearer</code>. Keys are
            free and given out by hand while the subnet is on testnet. <code>schema_id</code> is one of{" "}
            {facts.schemaIds.map((id, k) => (
              <span key={id}>
                {k > 0 && (k === facts.schemaIds.length - 1 ? " or " : ", ")}
                <code>{id}</code>
              </span>
            ))}
            .
          </p>
          <CommandBlock caption="A request (set KEY to your API key)" text={curl} copyLabel="the curl command" />
          <p className="muted">
            The answer is JSON with <code>result</code> (the fields), <code>confidence</code> (per field,
            when the miner gives one), <code>served_by</code> (the miner&apos;s hotkey, uid, latency and
            every miner tried), <code>accuracy</code> (that miner&apos;s measured accuracy on generated
            documents of the same type, from the published logs: there is no ground truth for an
            upload), <code>upload</code> (size, sha256, and what was sent on) and the privacy{" "}
            <code>notice</code>.
          </p>
          <CommandBlock
            caption={RECORDED_CAPTION}
            text={JSON.stringify(recorded, null, 2)}
            copyLabel="the recorded call"
            wrap
          />
          <CommandBlock
            caption="Example of the result format, not a recorded call: the true fields of a document the generator makes from seed 00…00 (document 4, receipt.v1; its sha256 4b1ccb9b… is in tests/golden/truth_v1.json)"
            text={JSON.stringify(example, null, 2)}
            copyLabel="the example"
            wrap
          />
        </section>

        <section className="section" aria-labelledby="limits">
          <h2 id="limits">Limits</h2>
          <ul className="muted limits">
            <li>
              Files up to {facts.maxUploadBytes / MiB} MiB: PNG, JPEG, or a PDF with one page. HEIC photos
              are refused: send a JPEG.
            </li>
            <li>
              Images up to {facts.maxPixels.toLocaleString("en-US")} pixels, no more than {facts.maxAspect}{" "}
              times longer than wide. The image is scaled to at most {facts.maxSide} pixels and its
              metadata removed before it leaves the server.
            </li>
            <li>
              Without an API key (the upload page): {d.ipPerHour} extractions per hour from one address,
              and only the first {d.dailyCalls - d.keyedReserve} of the day&apos;s {d.dailyCalls} miner
              calls.
            </li>
            <li>
              With an API key: {d.keyDaily} extractions per day per key, the same {d.ipPerHour} per hour
              from one address, and the last {d.keyedReserve} of the day&apos;s {d.dailyCalls} miner
              calls are kept for keys.
            </li>
            <li>
              The daily budget counts miner calls, not extractions: a retry on a second miner is a second
              call. {d.maxInflight} extractions run at a time. These are the defaults in the code; the
              live budget is shown above once the gateway is open.
            </li>
          </ul>
          <LedgerTable
            name="Errors"
            caption="Errors: the HTTP status and the error code in the JSON answer"
            head={
              <tr>
                <th scope="col" className="n">Status</th>
                <th scope="col">Code</th>
                <th scope="col">When</th>
              </tr>
            }
          >
            {facts.errors.map(([status, code, when]) => (
              <tr key={String(code)}>
                <td className="n">{status}</td>
                <td>
                  <code>{code}</code>
                </td>
                <td>{when}</td>
              </tr>
            ))}
          </LedgerTable>
        </section>

        <section className="section" aria-labelledby="privacy">
          <h2 id="privacy">Privacy</h2>
          <p>{facts.privacy}</p>
        </section>
      </main>
      <SiteFooter />
    </>
  );
}
