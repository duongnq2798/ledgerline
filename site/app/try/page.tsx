import type { Metadata } from "next";
import Link from "next/link";
import { AsOf } from "@/components/AsOf";
import { CommandBlock } from "@/components/CommandBlock";
import { LedgerTable } from "@/components/LedgerTable";
import { PageHead } from "@/components/PageHead";
import { SiteFooter } from "@/components/SiteFooter";
import { SiteHeader } from "@/components/SiteHeader";
import facts from "@/content/gateway.json";
import example from "@/content/receipt-example.json";
import recorded from "@/content/recorded-call.json";
import samples from "@/content/try-samples.json";
import notice from "@/components/Notice.module.css";
import { type Sample, TryDesk } from "@/components/TryDesk";
import desk from "@/components/TryDesk.module.css";
import { uploadsOpen } from "@/lib/config";
import type { Check, Json } from "@/lib/extraction";
import { curly } from "@/lib/format";
import { getGateway } from "@/lib/vps";

export const revalidate = 60;
export const metadata: Metadata = { title: "Try an invoice" };

const MiB = 1024 * 1024;

/** What is true of content/recorded-call.json, which is the gateway's answer byte for byte. */
const RECORDED_CAPTION =
  `A recorded call: the gateway’s answer, pretty-printed. Recorded 2026-12-11 17:42 UTC from the public gateway: POST /v1/extract?schema_id=receipt.v1 with an API key. The upload was a generated receipt, not a real person’s document (sha256 ${recorded.upload.sha256}). Request ${recorded.served_by.request_id}, served by uid 11. Its latency, 0.011 s, was answered from the miner’s 30-minute memory because an identical image had just been sent; that miner’s median latency in the published logs is 4.8 s (accuracy.miner.median_latency_s).`;

/** The samples in page order, told by what happened to each (test/extraction.test.ts pins the
 * three outcomes these words claim). */
const WORDS: Record<string, { tab: string; alt: string; story: string }> = {
  "vn_einvoice.v1": {
    tab: "Vietnamese e-invoice",
    alt: "A photographed Vietnamese VAT invoice with three rows",
    story: "The miner read every value correctly, and the arithmetic agrees.",
  },
  "receipt.v1": {
    tab: "Creased receipt",
    alt: "A creased, partly faded Vietnamese shop receipt with nineteen rows",
    story:
      "The miner misread a faint line, and the arithmetic shows it: the rows no longer add up. The checks do not catch everything. The receipt number is wrong too, and no sum can tell.",
  },
  "commercial_invoice.v1": {
    tab: "Export invoice",
    alt: "A photographed commercial invoice in euros with five rows",
    story:
      "The miner read every value correctly. The invoice itself is wrong: its total does not match its own subtotal. We put errors like this in some documents on purpose.",
  },
};
const SAMPLES: Sample[] = samples.map((x) => ({
  ...WORDS[x.schema_id]!,
  id: x.schema_id.split(".")[0]!,
  schemaId: x.schema_id,
  result: x.result as Json,
  checks: x.checks as Check[],
  servedBy: `Recorded in round ${x.round}: read by the miner at uid ${x.uid} in ${x.latency_s.toFixed(1)} s`,
  image: x.image,
  width: x.image_width,
  height: x.image_height,
  misread: x.misread,
}));
const SCHEMAS = [
  { id: "receipt.v2", label: "Receipt" },
  { id: "vn_einvoice.v1", label: "Vietnamese e-invoice (hóa đơn GTGT)" },
  { id: "commercial_invoice.v1", label: "Commercial invoice" },
];

export default async function TryPage() {
  const gw = await getGateway();
  const host = gw.state === "not-open" ? "http://HOST:8101" : gw.url;
  const curl = [
    'curl -H "Authorization: Bearer $KEY" -H "Content-Type: image/jpeg" \\',
    "  --data-binary @photo.jpg \\",
    `  "${host}/v1/extract?schema_id=receipt.v2"`,
  ].join("\n");
  const d = facts.defaults;
  const live = gw.state === "open" && uploadsOpen();
  return (
    <>
      <SiteHeader current="try" />
      <main id="main" className="wrap">
        <PageHead title="Try an invoice">
          {live
            ? "Pick a sample or send your own. See what a miner read beside the document, and whether the numbers add up."
            : "Pick a sample and see what a miner read beside the document, and whether the numbers add up."}
        </PageHead>

        <noscript>
          <p className="small muted">The buttons here need JavaScript.</p>
        </noscript>
        <TryDesk
          samples={SAMPLES}
          live={live}
          maxSide={facts.maxSide}
          schemas={SCHEMAS}
          notice={facts.banner}
          closed={
            gw.state === "open" ? (
              <>
                <p>
                  Send your own document from <a href={`${gw.url}/`}>the gateway&rsquo;s upload page</a>.
                </p>
                <p className="small muted">
                  It is plain HTTP on the validator&rsquo;s server, so your file crosses the network
                  unencrypted. {facts.banner}
                </p>
              </>
            ) : (
              <>
                <p className={notice.title}>
                  {gw.state === "not-open"
                    ? "The public endpoint is not open yet"
                    : gw.state === "failing"
                      ? "The gateway’s health check failed"
                      : "The gateway is not answering"}
                </p>
                {gw.state !== "not-open" && (
                  <p className="small">
                    <code>{gw.url}/health</code>: {gw.reason},{" "}
                    <AsOf at={gw.fetchedAt} verb={gw.state === "unreachable" && gw.stale ? "last read" : "checked"} />
                  </p>
                )}
                <p>
                  The samples show answers recorded in real rounds. You can also correct a miner&rsquo;s answer yourself, and score it
                  by the validator&rsquo;s own rules.
                </p>
                <p className={desk.next}>
                  <Link className={desk.button} href="/be-the-miner">
                    Score an answer
                  </Link>
                  <a className={desk.button} href="#api">
                    See what the API returns
                  </a>
                </p>
              </>
            )
          }
        />
        <p className="small muted" style={{ marginBlock: "1rem 3rem" }}>
          The samples are generated documents, so the truth is known. Struck-out values are what the
          miner got wrong.
          {gw.state === "open" && (
            <>
              {" "}
              {gw.health.budgetLeftToday} miner calls are left today, <AsOf at={gw.fetchedAt} />
            </>
          )}
        </p>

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
            The answer is JSON with <code>result</code> (the fields), <code>confidence</code> (per field, when the miner gives one), <code>served_by</code> (the miner&rsquo;s hotkey, uid, latency and
            every miner tried), <code>accuracy</code> (that miner&rsquo;s measured accuracy on generated
            documents of the same type, from the published logs: there is no ground truth for an
            upload), <code>upload</code> (size, sha256, and what was sent on) and the privacy{" "}
            <code>notice</code>.
          </p>
          <details>
            <summary>A recorded answer and an example of the result format</summary>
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
          </details>
        </section>

        <section className="section" aria-labelledby="limits">
          <h2 id="limits">Limits</h2>
          <ul className="muted limits">
            <li>
              Files up to {facts.maxUploadBytes / MiB} MiB: PNG, JPEG, or a PDF with one page. HEIC photos
              are refused: send a JPEG.
              {live && " From this page a file can be up to 4 MiB; a photo is made smaller in your browser first."}
            </li>
            <li>
              Images up to {facts.maxPixels.toLocaleString("en-US")} pixels, no more than {facts.maxAspect}{" "}
              times longer than wide. The image is scaled to at most {facts.maxSide} pixels and its
              metadata removed before it leaves the server.
            </li>
            <li>
              Without an API key (the upload page): {d.ipPerHour} extractions per hour from one address,
              and only the first {d.dailyCalls - d.keyedReserve} of the day&rsquo;s {d.dailyCalls} miner
              calls.
            </li>
            <li>
              With an API key: {d.keyDaily} extractions per day per key, the same {d.ipPerHour} per hour
              from one address, and the last {d.keyedReserve} of the day&rsquo;s {d.dailyCalls} miner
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
                <td>{curly(String(when))}</td>
              </tr>
            ))}
          </LedgerTable>
        </section>

        <section className="section" aria-labelledby="privacy">
          <h2 id="privacy">Privacy</h2>
          <p>{curly(facts.privacy)}</p>
          {live && <p>
            A file sent from this page reaches this site over HTTPS. A photo is scaled and its metadata
            removed in your browser first. The site keeps nothing and passes the file on to the server
            described above; that second hop is plain HTTP, so it is not encrypted there.
          </p>}
        </section>
      </main>
      <SiteFooter />
    </>
  );
}
