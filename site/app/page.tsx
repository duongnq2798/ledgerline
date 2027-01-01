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
import { rules } from "@/components/home/rules";
import { RuleTabs } from "@/components/home/RuleTabs";
import { RunCard, type RunView } from "@/components/home/RunCard";
import { Story } from "@/components/home/Story";
import { LiveDesk } from "@/components/live/LiveDesk";
import desk from "@/components/live/LiveDesk.module.css";
import history from "@/content/history.json";
import realReceipts from "@/content/real-receipts.json";
import recorded from "@/content/recorded-call.json";
import { MINER_COMMAND, MINING_URL, PITCH_VIDEO_LENGTH, PITCH_VIDEO_URL, REPO_URL, VIDEO_CAPTIONS, VIDEO_FILE, VIDEO_LENGTH, VIDEO_MADE, VIDEO_POSTER, VIDEO_URL, vpsUrl } from "@/lib/config";
import { roles } from "@/lib/content";
import type { History } from "@/lib/desk";
import { exhibit } from "@/lib/exhibit";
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

const newestPay = exhibit.pay.at(-1)!;

export default async function Home() {
  const [board, index, gateway] = await Promise.all([getLeaderboard(), getRoundIndex(), getGateway()]);
  const stamps = index.ok ? await getRecentStamps(index.data) : [];
  const live = homeLive({ base: vpsUrl(), roles, board, index, gateway, stamps });
  const liveDesk = await getDesk(index, stamps, history.to);
  const outside = board.ok ? board.data.rows.filter((r) => !Object.hasOwn(roles, r.hotkey)) : [];
  const answering = outside.filter((r) => r.validDocs > 0);
  const range = roundRange(live.cells);
  const mismatches = live.cells.filter((c) => c.word === "MISMATCH").length;
  const acc = recorded.accuracy;
  const resultRows: [string, string, string | null][] = [
    ["seller.name", `"${recorded.result.seller.name}"`, "seller.name"],
    ["invoice_number", `"${recorded.result.invoice_number}"`, "invoice_number"],
    ["issue_date", `"${recorded.result.issue_date}"`, "issue_date"],
    ["currency", `"${recorded.result.currency}"`, "currency"],
    ["subtotal", String(recorded.result.subtotal), "subtotal"],
    ["tax_total", String(recorded.result.tax_total), "tax_total"],
    ["total", String(recorded.result.total), "total"],
    ["line_items", `${recorded.result.line_items.length} rows`, null],
  ];
  const fields = acc.schema.fields as Record<string, { exact: number }>;

  return (
    <>
      <SiteHeader current="home" />
      <main id="main">
        {/* One real page, followed from its seed to its stamp. */}
        <Story
          hero={
            <>
              <h1 id="h-hero">Check the validator&apos;s math.</h1>
              <p className={s.lead}>
                Ledgerline is a Bittensor subnet that reads invoices and receipts into JSON. The validator makes every page, so it
                knows every right answer, and anyone can recompute every score.
              </p>
              <div className={s.actions}>
                <a className={`${s.btn} ${s.primary}`} href={MINING_URL}>
                  Run a miner
                </a>
                <Link className={s.btn} href="/verify">
                  Recompute a round
                </Link>
                {VIDEO_FILE !== "" && (
                  <DemoVideo
                    className={`${s.btn} ${s.quiet}`}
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
              {live.chip && (
                <StatusChip
                  round={live.chip.round}
                  word={live.chip.word}
                  href={`/rounds/${live.chip.round}`}
                  fetchedAt={live.chip.fetchedAt}
                  newest={live.chip.newest}
                />
              )}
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
              <h2 id="h-record">GitHub&apos;s machines check it every day</h2>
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

        <section className={s.rules} aria-labelledby="h-rules">
          <div className="container">
            <div className={s.headblock}>
              <h2 id="h-rules">Five rules, each with its check</h2>
            </div>
            <RuleTabs rules={rules} label="Rules" />
          </div>
        </section>

        {/* A's try window, on the real recorded gateway call. */}
        <section className={s.tryS} aria-labelledby="h-try">
          <div className={`container ${s.grid} ${s.tryGrid}`}>
            <div className={s.tryText}>
              <h2 id="h-try">For the business sending the documents</h2>
              <p className={s.lead}>
                Send an invoice or receipt image and get JSON back, with the serving miner&apos;s measured accuracy and the public
                rounds that measured it.
              </p>
              <dl className={s.market}>
                <div>
                  <dt>Who keys documents by hand</dt>
                  <dd>
                    In Vietnam, foreign suppliers&apos; invoices and packing lists are typed into customs declarations, and retail
                    receipts into accounting software. The country has more than 45,000 logistics firms and 912 qualified tax-agent
                    firms.
                  </dd>
                </div>
                <div>
                  <dt>Why a recomputable figure</dt>
                  <dd>
                    The only Vietnamese vendor accuracy figure we found is a marketing &ldquo;up to 98%&rdquo;. Here every miner is
                    re-measured about every 30 minutes, on generated documents.
                  </dd>
                </div>
                <div>
                  <dt>Measured on real receipts too</dt>
                  <dd>
                    On {realReceipts.receipts} photographs of real receipts from Indonesia, our two miners scored{" "}
                    {realReceipts.vlmB.real} and {realReceipts.vlm.real}; on generated ones, {realReceipts.vlmB.generated} and{" "}
                    {realReceipts.vlm.generated}.{" "}
                    <a className={s.tlink} href={doc("docs/evidence/cord/README.md")}>
                      The method
                    </a>
                  </dd>
                </div>
              </dl>
              <p className={s.note}>
                Path to revenue: {revenuePath(gateway)}. Figures and sources in the{" "}
                <a className={s.tlink} href={doc("docs/pitch.md")}>
                  go-to-market pitch
                </a>
                .
              </p>
              <div className={s.actions}>
                <Link className={s.btn} href="/try">
                  Try an invoice
                </Link>
              </div>
            </div>
            <div className={s.tryWin} role="group" aria-label="A recorded call to the gateway: the fields it returned and the miner that served it">
              <div className={s.winBar}>
                <span>
                  POST <b>/v1/extract</b>
                </span>
                <span className={s.testChip}>Recorded call · testnet</span>
              </div>
              <div className={s.served}>
                <div>
                  <p className={s.servedLbl}>Served by</p>
                  <p className={s.servedUid}>
                    uid {acc.miner.uid} <span>{roles[acc.hotkey] ?? "outside miner"}</span>
                  </p>
                </div>
                <p className={s.servedSkill}>
                  <b>{acc.miner.skill.toFixed(3)}</b>
                  <span>skill</span>
                </p>
                <dl className={s.servedFacts}>
                  <div>
                    <dt>Rounds scored</dt>
                    <dd>{acc.miner.rounds_scored}</dd>
                  </div>
                  <div>
                    <dt>Median latency</dt>
                    <dd>{acc.miner.median_latency_s.toFixed(1)} s</dd>
                  </div>
                  <div>
                    <dt>Measured through</dt>
                    <dd>round {acc.published_round}</dd>
                  </div>
                </dl>
              </div>
              <table className={s.tryTable}>
                <caption className="visually-hidden">
                  The fields the gateway returned, and this miner&apos;s exact-match rate on each field in the published rounds
                </caption>
                <thead>
                  <tr>
                    <th scope="col">Field</th>
                    <th scope="col">Value</th>
                    <th scope="col" className={s.num}>
                      Exact in {acc.schema.docs} docs
                    </th>
                  </tr>
                </thead>
                <tbody>
                  {resultRows.map(([k, v, f]) => (
                    <tr key={k}>
                      <th scope="row">
                        <code>{k}</code>
                      </th>
                      <td className={k === "seller.name" ? s.local : s.mono}>{v}</td>
                      <td className={`${s.num} ${s.mono}`}>
                        {f && fields[f] ? `${(fields[f].exact * 100).toFixed(0)}%` : `F1 ${acc.schema.line_items_f1.toFixed(3)}`}
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
              <p className={s.winFoot}>
                <span>
                  <code>{recorded.schema_id}</code> · a generated receipt, recorded 2026-12-11
                </span>
                <span>no ground truth for an upload</span>
              </p>
            </div>
          </div>
        </section>

        {/* B's three steps to mining. */}
        <section className={s.start} aria-labelledby="h-start">
          <div className="container">
            <div className={`${s.headblock} ${s.headSplit}`}>
              <h2 id="h-start">Start mining with one command</h2>
              <p className={s.lead}>No GPU needed with an API model. The command scores your miner first, and asks before it spends test TAO on registering it.</p>
            </div>
            <div className={`${s.cmds} ${s.startCmd} notebook`}>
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
            </div>
            <ol className={s.steps}>
              <li className={s.step}>
                <span className={s.stepN}>1</span>
                <h3>Connect any vision model</h3>
                <p>Paste the key of a hosted model, or use one on your own machine. It is tested on one page.</p>
                <pre className={`${s.stepCode} notebook`}>
                  <code>
                    <span className={s.c}>== 1. The model that reads the pages</span>
                    {"\n"}API key (hidden while you paste):{"\n"}Testing … on one page ...
                  </code>
                </pre>
              </li>
              <li className={s.step}>
                <span className={s.stepN}>2</span>
                <h3>Score it before you register</h3>
                <p>A test round on your machine, with the validator&apos;s own scoring. It never touches the chain.</p>
                <pre className={`${s.stepCode} notebook`}>
                  <code>
                    <span className={s.c}>== 4. A test round on this machine</span>
                    {"\n"}Your mean is …{"\n"}A round pays for what is above our OCR baseline
                  </code>
                </pre>
              </li>
              <li className={s.step}>
                <span className={s.stepN}>3</span>
                <h3>Register and take a row</h3>
                {answering.length > 0 ? (
                  <>
                    <p>
                      {answering.length === 1 ? "An outside miner is" : `${answering.length} outside miners are`} on the board now,
                      with {answering.length === 1 ? "its" : "their"} own model.
                    </p>
                    <dl className={`${s.stepCode} ${s.outsideCard}`}>
                      {answering.slice(0, 4).map((r) => (
                        <div key={r.uid}>
                          <dt>uid {r.uid}</dt>
                          <dd>
                            skill {fixed4(r.skill)} · {r.validDocs}/{r.docs} valid
                          </dd>
                        </div>
                      ))}
                    </dl>
                  </>
                ) : (
                  <p>Type y: it burns the test TAO for a place on netuid 697 and publishes your address. The next round scores you.</p>
                )}
                <p>
                  uid {exhibit.best.uid} is not ours. First scored in round {exhibit.round}, it held {Math.round(newestPay.best * 100)}% of the
                  weight by round {newestPay.round}.
                </p>
              </li>
            </ol>
            <p className={s.note}>
              Testnet, unaudited. Registering spends test TAO from your coldkey. Help: open a{" "}
              <a className={s.tlink} href={`${REPO_URL}/issues`}>GitHub issue</a>.{" "}
              <a className={s.tlink} href={MINING_URL}>The miner guide</a>
            </p>
          </div>
        </section>

        <section className={s.close} aria-labelledby="h-close">
          <div className={`container ${s.closeRow}`}>
            <h2 id="h-close">Run a miner, or check ours.</h2>
            <div className={s.actions}>
              <a className={`${s.btn} ${s.primary}`} href={MINING_URL}>
                Run a miner
              </a>
              <Link className={s.btn} href="/verify">
                Recompute a round
              </Link>
            </div>
            <p className={s.limits}>Testnet only, netuid 697, unaudited. Register with test TAO, and upload only documents you can share.</p>
          </div>
        </section>
      </main>
      <SiteFooter />
    </>
  );
}
