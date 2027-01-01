import Link from "next/link";
import { CopyButton } from "@/components/CopyButton";
import { DemoVideo } from "@/components/DemoVideo";
import { MatchStrip } from "@/components/MatchStrip";
import n from "@/components/Notice.module.css";
import { Provenance } from "@/components/Provenance";
import { SiteFooter } from "@/components/SiteFooter";
import { SiteHeader } from "@/components/SiteHeader";
import { StatusChip } from "@/components/StatusChip";
import { VpsDown } from "@/components/VpsDown";
import { Close } from "@/components/home/Close";
import { RunCard, type RunView } from "@/components/home/RunCard";
import { Story } from "@/components/home/Story";
import { LiveDesk } from "@/components/live/LiveDesk";
import desk from "@/components/live/LiveDesk.module.css";
import history from "@/content/history.json";
import realReceipts from "@/content/real-receipts.json";
import samples from "@/content/try-samples.json";
import { MINER_COMMAND, MINING_URL, PITCH_VIDEO_LENGTH, PITCH_VIDEO_URL, REPO_URL, VIDEO_CAPTIONS, VIDEO_FILE, VIDEO_LENGTH, VIDEO_MADE, VIDEO_POSTER, VIDEO_URL, vpsUrl } from "@/lib/config";
import { roles } from "@/lib/content";
import type { History } from "@/lib/desk";
import { fixed4 } from "@/lib/format";
import { homeLive } from "@/lib/home";
import { verifyCommand } from "@/lib/judge";
import { countLine, excerpt, GITHUB_EXCERPT, githubRun, githubRunUrl, type Run } from "@/lib/runcard";
import { getDesk, getGateway, getLeaderboard, getRecentStamps, getRoundIndex } from "@/lib/vps";
import { revenuePath, roundRange } from "@/lib/words";
import s from "./home.module.css";

export const revalidate = 60;

const doc = (path: string) => `${REPO_URL}/blob/main/${path}`;

function view(run: Run): RunView {
  return {
    command: run.command,
    captured: run.captured,
    round: run.round,
    formula: run.formula,
    lines: excerpt(run, GITHUB_EXCERPT),
    count: countLine(run),
    verdict: run.verdict,
    exit: run.exit,
  };
}

/** One generated e-invoice of a published round and the answer a miner gave to it (content/try-samples.json). */
const paper = samples.find((x) => x.schema_id === "vn_einvoice.v1")!;
const answer = paper.result as unknown as { seller: { name: string; tax_id: string }; line_items: unknown[] } & Record<
  "invoice_number" | "issue_date" | "subtotal" | "tax_total" | "total",
  string | number
>;
const FIELDS: [string, string | number, local?: true][] = [
  ["seller.name", answer.seller.name, true],
  ["seller.tax_id", answer.seller.tax_id],
  ["invoice_number", answer.invoice_number],
  ["issue_date", answer.issue_date],
  ["line_items", answer.line_items.length],
  ["subtotal", answer.subtotal],
  ["tax_total", answer.tax_total],
  ["total", answer.total],
];

export default async function Home() {
  const [board, index, gateway] = await Promise.all([getLeaderboard(), getRoundIndex(), getGateway()]);
  const stamps = index.ok ? await getRecentStamps(index.data) : [];
  const live = homeLive({ base: vpsUrl(), roles, board, index, gateway, stamps });
  const liveDesk = await getDesk(index, stamps, history.to);
  const outside = board.ok ? board.data.rows.filter((r) => !Object.hasOwn(roles, r.hotkey)) : [];
  const answering = outside.filter((r) => r.validDocs > 0);
  const range = roundRange(live.cells);
  const mismatches = live.cells.filter((c) => c.word === "MISMATCH").length;
  return (
    <>
      <SiteHeader current="home" />
      <main id="main">
        {/* One real page, followed from its seed to its stamp. */}
        <Story
          hero={
            <>
              <h1 id="h-hero">Check the validator’s math.</h1>
              <p className={s.lead}>
                Ledgerline is a Bittensor subnet that reads invoices and receipts into JSON. Our validator makes every page, so it
                knows every right answer, and anyone can recompute every score.
              </p>
              <div className={s.actions}>
                <a className={`${s.btn} ${s.primary}`} href={MINING_URL}>
                  Run a miner
                </a>
                <Link className={s.btn} href="/verify">
                  Recompute a round
                </Link>
              </div>
              <div className={s.aside}>
                {live.chip && (
                  <StatusChip
                    round={live.chip.round}
                    word={live.chip.word}
                    href={`/rounds/${live.chip.round}`}
                    fetchedAt={live.chip.fetchedAt}
                    newest={live.chip.newest}
                  />
                )}
                {VIDEO_FILE !== "" && (
                  <DemoVideo
                    className={s.quiet}
                    src={VIDEO_FILE}
                    poster={VIDEO_POSTER}
                    captions={VIDEO_CAPTIONS}
                    length={VIDEO_LENGTH}
                    made={VIDEO_MADE}
                    youtube={VIDEO_URL}
                    pitch={{ url: PITCH_VIDEO_URL, length: PITCH_VIDEO_LENGTH }}
                  />
                )}
              </div>
            </>
          }
        />

        {/* The live desk: the subnet as its public logs show it, read again while the page is open. */}
        <section className={desk.desk} aria-label="The subnet, live">
          <div className="container">
            {liveDesk ? (
              <LiveDesk initial={liveDesk} history={history as History} />
            ) : (
              <VpsDown url={index.url} reason={index.ok ? "no round log could be read" : index.reason} />
            )}
          </div>
        </section>

        {/* A real run on a machine that is not ours, then the validator's own verdicts. */}
        <section className={s.record} aria-labelledby="h-record">
          <div className={`container ${s.grid} ${s.recordGrid}`}>
            <div className={s.recordLeft}>
              <h2 id="h-record">GitHub&rsquo;s machines check it every day</h2>
              <p className={s.lead}>
                They download the newest public round and recompute it, chain checks included. Yours can run the same check in one
                command.
              </p>
              <div className={s.command}>
                <code>{verifyCommand(null)} --chain</code>
                <CopyButton text={`${verifyCommand(null)} --chain`} label="the command that recomputes the newest round" />
              </div>
              <p className={s.note}>
                Linux or macOS with <code>uv</code>; leave out <code>--chain</code> on Windows.{" "}
                <Link className={s.tlink} href="/verify">
                  How to read the result
                </Link>
              </p>
            </div>
            <div className={s.runCard}>
              <RunCard run={view(githubRun)} where="on a GitHub runner" href={githubRunUrl} />
            </div>
            <div className={s.strip}>
              <h3>
                {index.ok && range ? `${mismatches} MISMATCH in ${range.toLowerCase()}` : "The validator stamps itself"}
              </h3>
              <p className={s.note}>After each round the validator recomputes its own public files and stamps the round.</p>
              {index.ok ? (
                live.cells.length > 0 ? (
                  <MatchStrip cells={live.cells} />
                ) : (
                  <div className={n.notice} role="status">
                    <p className={n.title}>No round has been published yet</p>
                  </div>
                )
              ) : (
                <VpsDown url={index.url} reason={index.reason} />
              )}
              {live.fetchedAt && live.sources.length > 0 && <Provenance fetchedAt={live.fetchedAt} sources={live.sources} />}
              {live.missing.length > 0 && (
                <ul className={s.missing}>
                  {live.missing.map((m) => (
                    <li key={m.label}>
                      Not shown: {m.label}. <span className={s.url}>{m.url}</span> could not be read ({m.reason}).
                    </li>
                  ))}
                </ul>
              )}
            </div>
          </div>
        </section>

        {/* The same work on a document a business would send: a published round's page and its answer. */}
        <section className={s.tryS} aria-labelledby="h-try">
          <div className={`container ${s.grid} ${s.tryGrid}`}>
            <div className={s.tryText}>
              <h2 id="h-try">For the business sending the documents</h2>
              <p className={s.lead}>
                Send an invoice or a receipt as a photo and get JSON back, with the serving miner&rsquo;s measured accuracy and the
                public rounds that measured it.
              </p>
              <dl className={s.market}>
                <div>
                  <dt>Typed by hand today</dt>
                  <dd>
                    In Vietnam, foreign suppliers&rsquo; invoices are typed into customs declarations, and retail receipts into
                    accounting software.
                  </dd>
                </div>
                <div>
                  <dt>An accuracy figure you can check</dt>
                  <dd>Every miner is measured again about every 30 minutes, on documents whose answers are known.</dd>
                </div>
                <div>
                  <dt>Measured on real receipts too</dt>
                  <dd>
                    On the totals, tax, payment and rows of {realReceipts.receipts} photographed Indonesian receipts, our two miners
                    scored {realReceipts.vlmB.real} and {realReceipts.vlm.real}; on generated ones, {realReceipts.vlmB.generated} and{" "}
                    {realReceipts.vlm.generated}.{" "}
                    <a className={s.tlink} href={doc("docs/evidence/cord/README.md")}>
                      The method
                    </a>
                  </dd>
                </div>
              </dl>
              <div className={s.actions}>
                <Link className={s.btn} href="/try">
                  Try an invoice
                </Link>
              </div>
              <p className={s.note}>
                Path to revenue: {revenuePath(gateway)}.{" "}
                <a className={s.tlink} href={doc("docs/pitch.md")}>
                  The go-to-market pitch
                </a>
              </p>
            </div>
            <figure className={s.paper}>
              {/* eslint-disable-next-line @next/next/no-img-element */}
              <img
                src={paper.image}
                width={paper.image_width}
                height={paper.image_height}
                loading="lazy"
                decoding="async"
                alt={`A photographed Vietnamese VAT invoice with ${answer.line_items.length} rows`}
              />
              <dl className={s.fields}>
                {FIELDS.map(([k, v, local]) => (
                  <div key={k}>
                    <dt>{k}</dt>
                    <dd className={local && s.local}>{k === "line_items" ? `${v} rows` : typeof v === "number" ? v : `"${v}"`}</dd>
                  </div>
                ))}
              </dl>
              <figcaption>
                A generated e-invoice from <Link href={`/rounds/${paper.round}`}>round {paper.round}</Link>, read by miner {paper.uid}, ours,
                in {paper.latency_s.toFixed(1)} s. Every value is right, and the rows add up to the total.
              </figcaption>
            </figure>
          </div>
        </section>

        {/* One command, and what it does in order. */}
        <section className={s.start} aria-labelledby="h-start">
          <div className="container">
            <div className={`${s.headblock} ${s.headSplit}`}>
              <h2 id="h-start">Start mining with one command</h2>
              <p className={s.lead}>No GPU needed with an API model. The command scores your miner first, and asks before it spends test TAO on registering it.</p>
            </div>
            <div className={`${s.cmds} ${s.startCmd}`}>
              <div className={s.cmdsHead}>
                <b>Linux, macOS or WSL2</b>
                <a href="/miner.sh">Read the script</a>
              </div>
              <div className={s.cmd}>
                <pre>
                  <code>{MINER_COMMAND}</code>
                </pre>
                <CopyButton text={MINER_COMMAND} label="the command that sets up a miner" />
              </div>
              <ol className={s.steps}>
                <li>
                  <h3>Connect any vision model</h3>
                  <p>Paste the key of a hosted model, or use one on your own machine. It is tested on one page.</p>
                  <pre>
                    <code>
                      <b>== 1. The model that reads the pages</b>
                      {"\n"}API key (hidden while you paste):{"\n"}Testing … on one page ...
                    </code>
                  </pre>
                </li>
                <li>
                  <h3>Score it before you register</h3>
                  <p>A test round on your machine, with the validator&rsquo;s own scoring. It never touches the chain.</p>
                  <pre>
                    <code>
                      <b>== 4. A test round on this machine</b>
                      {"\n"}Your mean is …{"\n"}A round pays for what is above our OCR baseline
                    </code>
                  </pre>
                </li>
                <li>
                  <h3>Register and take a row</h3>
                  <p>Type y: it burns the test TAO for a place on netuid 697 and publishes your address. The next round scores you.</p>
                  {answering.length > 0 && (
                    <dl>
                      <dt>Run by other people, on the board now</dt>
                      {answering.slice(0, 4).map((r) => (
                        <dd key={r.uid}>
                          <span>miner {r.uid}</span> skill {fixed4(r.skill)}, {r.validDocs}/{r.docs} valid
                        </dd>
                      ))}
                    </dl>
                  )}
                </li>
              </ol>
            </div>
            <p className={s.note}>
              Testnet, unaudited. Registering spends test TAO from your coldkey. Help: open a{" "}
              <a className={s.tlink} href={`${REPO_URL}/issues`}>GitHub issue</a>.{" "}
              <a className={s.tlink} href={MINING_URL}>The miner guide</a>
            </p>
          </div>
        </section>

        <Close>
          <h2 id="h-close">Run a miner, or check ours.</h2>
          <div className={s.actions}>
            <a className={`${s.btn} ${s.primary}`} href={MINING_URL}>
              Run a miner
            </a>
            <Link className={s.btn} href="/verify">
              Recompute a round
            </Link>
          </div>
          <p>Testnet only, netuid 697, unaudited. Register with test TAO, and upload only documents you can share.</p>
        </Close>
      </main>
      <SiteFooter />
    </>
  );
}
