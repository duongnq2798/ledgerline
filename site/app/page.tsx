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
import { RuleTabs } from "@/components/home/RuleTabs";
import { RunCard, type RunView } from "@/components/home/RunCard";
import { LiveDesk } from "@/components/live/LiveDesk";
import desk from "@/components/live/LiveDesk.module.css";
import history from "@/content/history.json";
import outsideRecord from "@/content/outside-miner.json";
import realReceipts from "@/content/real-receipts.json";
import record from "@/content/record.json";
import recorded from "@/content/recorded-call.json";
import { boardView, pct } from "@/lib/board";
import { dataUrl, MINER_COMMAND, MINING_URL, PITCH_VIDEO_LENGTH, PITCH_VIDEO_URL, REPO_URL, VIDEO_CAPTIONS, VIDEO_FILE, VIDEO_LENGTH, VIDEO_LINK, VIDEO_MADE, VIDEO_POSTER, VIDEO_URL, vpsUrl } from "@/lib/config";
import { roles, shareStory, specimen } from "@/lib/content";
import { fixed4 } from "@/lib/format";
import type { History } from "@/lib/desk";
import { homeLive } from "@/lib/home";
import { logName, verifyCommand } from "@/lib/judge";
import { chainRun, countLine, excerpt, quickRun, type Run } from "@/lib/runcard";
import { getDesk, getGateway, getLeaderboard, getRecentStamps, getRoundIndex } from "@/lib/vps";
import { diffParts, gatewayWord, revenuePath, roundRange } from "@/lib/words";
import s from "./home.module.css";

export const revalidate = 60;

const doc = (path: string) => `${REPO_URL}/blob/main/${path}`;

/** Facts read from the published round-135 log (clusters.links, weights.u16, chain_value, drand_*,
 * seed) on 2026-12-17; the run card's recorded runs print the same u16 vector. */
const R135 = {
  chainValue: "27866d70f7a828e0",
  drandRound: 34761108,
  drandRandomness: "e4d63451842e6562",
  seed: "f0b8328675f8fae5",
  llr: "15.94",
  llrMistakes: 16,
  identityDocs: 400,
};
/** The self-check's whole record, written by scripts/site_record.py from every published log and
 * check file: rounds before `checkedFrom` ran before the checker existed, every round from it to
 * `round` read MATCH. Dated, because the live strip below only covers the newest 48 rounds. */
const RECORD_AT = {
  date: new Intl.DateTimeFormat("en-GB", { day: "numeric", month: "long", year: "numeric", timeZone: "UTC" }).format(new Date(record.read_at)),
  round: record.round,
  checkedFrom: record.checked_from,
  firstRound: record.first_round,
};

function view(run: Run): RunView {
  return {
    command: run.command,
    captured: run.captured,
    round: run.round,
    formula: run.formula,
    lines: excerpt(run),
    count: countLine(run),
    verdict: run.verdict,
    exit: run.exit,
  };
}

/** A role from content/roles.json, said plainly; a hotkey that is not ours is an outside miner. */
function who(role: string | null): { name: string; tag: string } {
  if (role === null) return { name: "outside miner", tag: "not ours" };
  if (role.startsWith("floor: ")) return { name: role.slice(7), tag: "floor" };
  if (role.endsWith("copy")) return { name: role.replace(/ copy$/, ""), tag: "copy" };
  return { name: role.replace(/^honest /, ""), tag: "honest" };
}

function FieldDiff() {
  const miss = specimen.fields.filter((f) => f.score < 1);
  const shown = [
    ...specimen.fields.filter((f) => f.score === 1 && ["invoice_number", "issue_date", "incoterms", "seller.tax_id", "total"].includes(f.name)),
    ...miss,
  ].sort((a, b) => specimen.fields.indexOf(a) - specimen.fields.indexOf(b));
  return (
    <figure className={s.diff}>
      <div className={s.diffHead}>
        <p>
          Round {specimen.round}, document {specimen.docIndex} of {specimen.docCount}
        </p>
        <code>{specimen.schemaId}</code>
      </div>
      <p className={s.diffSub}>
        uid {specimen.miner.uid}&apos;s answer against the truth · document score <b>{specimen.docScore.toFixed(3)}</b>
      </p>
      <table className={s.diffTable}>
        <caption className="visually-hidden">Fields of the document, the answer and the score of each</caption>
        <thead>
          <tr>
            <th scope="col">Field</th>
            <th scope="col">Answer</th>
            <th scope="col" className={s.num}>
              Score
            </th>
          </tr>
        </thead>
        <tbody>
          {shown.map((f) => {
            if (f.score === 1 || f.truth === null || f.miner === null)
              return (
                <tr key={f.name}>
                  <th scope="row">
                    <code>{f.name}</code>
                  </th>
                  <td>{f.miner ?? <span className={s.null}>null</span>}</td>
                  <td className={s.num}>{f.score.toFixed(2)}</td>
                </tr>
              );
            const d = diffParts(f.truth, f.miner);
            return (
              <tr key={f.name} className={s.miss}>
                <th scope="row">
                  <code>{f.name}</code>
                </th>
                <td>
                  <span className={s.pair}>
                    <span>
                      <em>truth</em> {d.pre}
                      <mark>{d.a}</mark>
                      {d.post}
                    </span>
                    <span>
                      <em>answer</em> {d.pre}
                      <mark>{d.b}</mark>
                      {d.post}
                    </span>
                  </span>
                </td>
                <td className={s.num}>{f.score.toFixed(2)}</td>
              </tr>
            );
          })}
        </tbody>
      </table>
      <figcaption>
        {shown.length} of {specimen.fields.length} fields shown. doc_acc = 0.65 × header fields + 0.35 × line-item F1.
      </figcaption>
    </figure>
  );
}

export default async function Home() {
  const [board, index, gateway] = await Promise.all([getLeaderboard(), getRoundIndex(), getGateway()]);
  const stamps = index.ok ? await getRecentStamps(index.data) : [];
  const live = homeLive({ base: vpsUrl(), roles, board, index, gateway, stamps });
  const liveDesk = await getDesk(index, stamps, history.to);
  const entries = index.ok ? index.data.entries : [];
  const first = entries[0]?.round ?? null;
  const published = entries.length;
  const bv = board.ok ? boardView(board.data, roles) : null;
  const outside = board.ok ? board.data.rows.filter((r) => !Object.hasOwn(roles, r.hotkey)) : [];
  // The card shows a live outside miner only while it answers; its record stands either way.
  const answering = outside.filter((r) => r.validDocs > 0);
  const outsideRun = outsideRecord.longest_run_over_half;
  const top = board.ok ? board.data.rows[0] : undefined;
  const range = roundRange(live.cells);
  const matches = live.cells.filter((c) => c.word === "MATCH").length;
  const mismatches = live.cells.filter((c) => c.word === "MISMATCH").length;
  const before = shareStory.before;
  const after = shareStory.after;
  const moved = Math.round((after.vlmBShare - before.vlmBShare) * 1000) / 10;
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

  const rules = [
    {
      id: "truth",
      tab: "Exact truth",
      panel: (
        <>
          <h3>Exact truth, no judge</h3>
          <p>
            Every document is rendered from JSON the validator already holds: no human labels, no LLM judge. Amounts, IDs and dates
            must match exactly, text is scored by character error rate, and line items are paired by the Hungarian algorithm.
          </p>
          <FieldDiff />
          <p className={s.note}>
            Checked by <code>ground_truth</code> against each document&apos;s <code>truth_sha256</code>.{" "}
            <Link href="/be-the-miner">Score an answer by these rules yourself</Link>.
          </p>
        </>
      ),
    },
    {
      id: "seed",
      tab: "Unpickable seed",
      panel: (
        <>
          <h3>A seed the validator can&apos;t pick</h3>
          <p>A hash chain committed on chain before the round, mixed with that round&apos;s drand pulse.</p>
          <table className={s.mini}>
            <caption className="visually-hidden">Seed inputs of round 135</caption>
            <thead>
              <tr>
                <th scope="col">Round 135</th>
                <th scope="col">Value</th>
                <th scope="col">Checked by</th>
              </tr>
            </thead>
            <tbody>
              <tr>
                <td>Chain value</td>
                <td className={s.mono}>{R135.chainValue}…</td>
                <td>
                  <code>chain_link</code>
                </td>
              </tr>
              <tr>
                <td>drand round {R135.drandRound}</td>
                <td className={s.mono}>{R135.drandRandomness}…</td>
                <td>
                  <code>chain_drand</code>
                </td>
              </tr>
              <tr>
                <td>Seed</td>
                <td className={s.mono}>{R135.seed}…</td>
                <td>
                  <code>seed</code>
                </td>
              </tr>
            </tbody>
          </table>
          <p className={s.note}>
            A picked seed cannot hash to the committed <code>s_0</code>, so <code>chain_link</code> prints FAIL.
          </p>
        </>
      ),
    },
    {
      id: "recompute",
      tab: "Recomputable rounds",
      panel: (
        <>
          <h3>Every round recomputable</h3>
          <p>Any check that differs prints FAIL; the run ends MISMATCH and exits 1.</p>
          <table className={s.mini}>
            <caption className="visually-hidden">ledgerline recompute exit codes</caption>
            <thead>
              <tr>
                <th scope="col">Exit</th>
                <th scope="col">Last line or cause</th>
              </tr>
            </thead>
            <tbody>
              <tr>
                <td>
                  <code>0</code>
                </td>
                <td>
                  <span className={`${s.chip} ${s.chipOk}`}>MATCH</span>
                </td>
              </tr>
              <tr>
                <td>
                  <code>1</code>
                </td>
                <td>
                  <span className={s.chip}>MISMATCH</span>
                </td>
              </tr>
              <tr>
                <td>
                  <code>2</code>
                </td>
                <td>Input error, such as a file whose sha256 differs from the index</td>
              </tr>
              <tr>
                <td>
                  <code>3</code>
                </td>
                <td>Inconclusive, never a pass</td>
              </tr>
            </tbody>
          </table>
          <p className={s.note}>Skipped checks are listed as skipped, never as passed.</p>
        </>
      ),
    },
    {
      id: "copies",
      tab: "Copies paid once",
      panel: (
        <>
          <h3>Copies share one paycheck</h3>
          <p>A shared coldkey, identical answers or the same rare mistakes put hotkeys in one cluster, and the cluster is paid once.</p>
          <table className={s.mini}>
            <caption className="visually-hidden">Cluster links in round 135</caption>
            <thead>
              <tr>
                <th scope="col">Round 135 link</th>
                <th scope="col">Kind</th>
                <th scope="col" className={s.num}>
                  Weight (u16)
                </th>
              </tr>
            </thead>
            <tbody>
              <tr>
                <td className={s.mono}>uid 12</td>
                <td>alone</td>
                <td className={`${s.num} ${s.mono}`}>65535</td>
              </tr>
              <tr>
                <td className={s.mono}>uids 8, 9, 10, 11</td>
                <td>
                  <code>identity</code>, {R135.identityDocs} of {R135.identityDocs} documents
                </td>
                <td className={`${s.num} ${s.mono}`}>31890 each</td>
              </tr>
              <tr>
                <td className={s.mono}>uid 13 to 11</td>
                <td>
                  <code>llr</code> {R135.llr}, {R135.llrMistakes} rare mistakes
                </td>
                <td className={`${s.num} ${s.mono}`}>31890</td>
              </tr>
              <tr>
                <td className={s.mono}>uids 3, 4, 5, 6</td>
                <td>
                  <code>coldkey</code>
                </td>
                <td className={`${s.num} ${s.mono}`}>0</td>
              </tr>
            </tbody>
          </table>
          <dl className={s.links}>
            <div>
              {/* ledgerline/score/mechanism.py: identity_share 0.9, identity_min_docs 20, window 50. */}
              <dt>
                <code>identity</code>
              </dt>
              <dd>
                Answers at least 90% identical on at least 20 shared documents in the last 50 rounds. Correct answers count too, so
                two honest miners that are almost never wrong are linked as well (
                <a href={doc("docs/sim/results.md#identity-false-links-between-independent-honest-miners")}>simulator results</a>).
              </dd>
            </div>
            <div>
              {/* ledgerline/score/llr.py is_linked: LLR >= tau and >= 10 informative values. */}
              <dt>
                <code>llr</code>
              </dt>
              <dd>
                Shared rare mistakes at least 1,000 times likelier from copying than by chance (<code className={s.nw}>τ = ln 1000</code>
                ), with at least 10 such mistakes in the last 50 rounds.
              </dd>
            </div>
            <div>
              <dt>
                <code>coldkey</code>
              </dt>
              <dd>Hotkeys on one coldkey are one cluster.</dd>
            </div>
          </dl>
          <details className={s.limit}>
            <summary>The known limit</summary>
            <p>
              The live perturbed copy changes only letter case, spacing and Unicode form, which the comparison ignores, so it is
              linked as an exact copy. A copy that changes a real value on more than 10% of documents escapes the identity rule, and only the LLR link can
              catch it, from the source&apos;s rare mistakes. Replayed on the published logs, a copy of vlm that changes one character
              in every text field is not linked (LLR 0.52 on 46 shared rare mistakes, threshold 6.91). Copies of a miner that is
              almost never wrong can escape both rules: in the simulator, an operator wrong on 0.2% of fields is never linked to its
              copies. <a href={doc("docs/sim/results.md#limit-copies-of-a-near-perfect-miner")}>Simulator results and replay</a>
            </p>
          </details>
        </>
      ),
    },
    {
      id: "baseline",
      tab: "Paid above baseline",
      panel: (
        <>
          <h3>Paid only above baseline</h3>
          <p>Skill is accuracy above the validator&apos;s own OCR: 0 is no better, 1 is every field right within 8&nbsp;s.</p>
          <table className={s.mini}>
            <caption className="visually-hidden">Floor miners</caption>
            <thead>
              <tr>
                <th scope="col">Floor miner</th>
                <th scope="col">Strategy</th>
                <th scope="col" className={s.num}>
                  Weight at round {after.round}
                </th>
              </tr>
            </thead>
            <tbody>
              {[3, 4, 5, 6].map((uid, k) => (
                <tr key={uid}>
                  <td className={s.mono}>uid {uid}</td>
                  <td>
                    <code>{["baseline", "random", "prior", "oversize"][k]}</code>
                  </td>
                  <td className={`${s.num} ${s.mono}`}>0</td>
                </tr>
              ))}
            </tbody>
          </table>
          <p className={s.note}>
            Checked by <code>baseline</code> and <code>skills</code> in every recompute.
          </p>
        </>
      ),
    },
  ];

  return (
    <>
      <SiteHeader current="home" />
      <main id="main">
        {/* Banner hero: the head on its own row, the run starts above the fold. */}
        <section className={s.hero} aria-labelledby="h-hero">
          <div className={`container ${s.grid} ${s.heroGrid}`}>
            <h1 id="h-hero">Check the validator&apos;s math.</h1>
            <div className={s.heroSide}>
              <p className={s.lead}>
                Ledgerline is a Bittensor subnet that turns invoices and receipts into JSON. Anyone can recompute every score from the
                public round log.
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
            </div>
          </div>
        </section>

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

        {/* The signature: a real recorded run, and the log it read. */}
        <section className={s.run} aria-label={`A recorded recompute of round ${chainRun.round}`}>
          <div className={`container ${s.grid} ${s.runGrid}`}>
            <div className={s.runCard}>
              <RunCard chain={view(chainRun)} quick={view(quickRun)} />
            </div>
            <aside className={s.sheet} aria-label="What the round log holds">
              <div className={s.sheetHead}>
                <code>{logName(specimen.round)}</code>
                <span>Published two tempos after the round</span>
              </div>
              <figure className={s.sheetDoc}>
                <div className={s.frame}>
                  {/* eslint-disable-next-line @next/next/no-img-element */}
                  <img
                    src={specimen.image}
                    width={specimen.imageWidth}
                    height={specimen.imageHeight}
                    alt={`Document ${specimen.docIndex} of round ${specimen.round}: a commercial invoice made by the subnet's generator from the round's seed`}
                    loading="lazy"
                    decoding="async"
                  />
                </div>
                <figcaption>
                  Document {specimen.docIndex} of {specimen.docCount}, rendered from the seed
                </figcaption>
              </figure>
              <dl className={s.keys}>
                <div>
                  <dt>Seed inputs</dt>
                  <dd>chain_value, drand_*, seed</dd>
                </div>
                <div>
                  <dt>Documents</dt>
                  <dd>docs[8].truth_sha256</dd>
                </div>
                <div>
                  <dt>Signed answers</dt>
                  <dd>results[].sig</dd>
                </div>
                <div>
                  <dt>Clusters</dt>
                  <dd>clusters.links</dd>
                </div>
                <div>
                  <dt>Weights</dt>
                  <dd>weights.u16</dd>
                </div>
              </dl>
              <p className={s.sheetLink}>
                <a className={s.tlink} href={`${dataUrl()}/rounds/${logName(specimen.round)}`}>
                  Download the log
                </a>
              </p>
            </aside>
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

        {/* B's scoreboard window, on live data. */}
        <section className={s.board} aria-labelledby="h-board">
          <div className={`container ${s.grid} ${s.boardGrid}`}>
            <div className={s.boardText}>
              <h2 id="h-board">Who is paid right now</h2>
              <p className={s.lead}>
                Miners are grouped by cluster. A cluster is paid once, at its best member&apos;s skill, so five hotkeys of one
                operator earn what one would.
              </p>
              <figure className={s.em} aria-label={`Emission share, round ${before.round} and round ${after.round}`}>
                <figcaption className={s.emHead}>
                  <b>Linking one copy</b>
                  <span>
                    rounds {before.round} → {after.round}
                  </span>
                </figcaption>
                {[before, after].map((side) => (
                  <div className={s.emRow} key={side.round}>
                    <p className={s.emLab}>
                      <span>
                        Round <b>{side.round}</b>
                      </span>
                      <span>{side.noisyLinked ? "noisy copy linked to the cluster" : "noisy copy paid on its own"}</span>
                    </p>
                    <div className={s.emBar} aria-hidden="true">
                      <span className={s.emOp} style={{ width: `${side.operatorShare * 100}%` }}>
                        operator {pct(side.operatorShare)}
                      </span>
                      <span className={s.emB} style={{ width: `${side.vlmBShare * 100}%` }}>
                        {pct(side.vlmBShare)}
                      </span>
                    </div>
                    <p className="visually-hidden">
                      Operator {pct(side.operatorShare)}, vlm-b {pct(side.vlmBShare)}.
                    </p>
                  </div>
                ))}
                <p className={s.emDelta}>
                  <b>+{moved} points</b> to vlm-b, our second honest miner.{" "}
                  <Link className={s.tlink} href={`/rounds/${after.round}`}>
                    Round {after.round}
                  </Link>
                </p>
              </figure>
            </div>
            <div className={s.boardWin}>
              {board.ok && bv ? (
                <div className={s.win}>
                  <div className={s.winBar}>
                    <span>
                      Ledgerline <i>/</i> <b>Leaderboard</b>
                    </span>
                    <span className={s.winNet}>testnet · 697</span>
                  </div>
                  <dl className={s.winStatus}>
                    <div>
                      <dt>Round</dt>
                      <dd>{board.data.round}</dd>
                    </div>
                    <div>
                      <dt>Weights set</dt>
                      <dd>{board.data.weightsRound === null ? "unknown" : `at round ${board.data.weightsRound}`}</dd>
                    </div>
                    <div>
                      <dt>Self-check</dt>
                      <dd>{live.chip?.word ?? "not checked"}</dd>
                    </div>
                  </dl>
                  <table className={s.lb}>
                    <caption className="visually-hidden">
                      Leaderboard at round {board.data.round}, grouped by cluster, highest share first
                    </caption>
                    <thead>
                      <tr>
                        <th scope="col">uid</th>
                        <th scope="col">Miner</th>
                        <th scope="col" className={s.num}>
                          Skill
                        </th>
                        <th scope="col" className={`${s.num} ${s.wide}`}>
                          Valid
                        </th>
                        <th scope="col" className={`${s.num} ${s.wide}`}>
                          Latency
                        </th>
                        <th scope="col" className={s.num}>
                          Share
                        </th>
                      </tr>
                    </thead>
                    {bv.groups.map((g) => (
                      <tbody key={g.key} className={g.members.length > 1 ? s.group : undefined}>
                        {g.members.length > 1 && (
                          <tr className={s.groupHead}>
                            <th scope="rowgroup" colSpan={6}>
                              <b>{g.members.every((m) => m.row.skill === 0) ? "Floor miners" : "One cluster"}</b> · {g.members.length}{" "}
                              hotkeys, paid once{g.share !== null && ` · ${pct(g.share)} together`}
                            </th>
                          </tr>
                        )}
                        {g.members.map((m) => {
                          const w = who(m.role);
                          return (
                            <tr key={m.row.uid} className={m.muted ? s.muted : undefined}>
                              <td className={s.mono}>{m.row.uid}</td>
                              <td>
                                <span className={s.who}>
                                  {w.name}
                                  <span className={`${s.tag} ${m.role === null ? s.tagOut : ""}`}>{w.tag}</span>
                                </span>
                              </td>
                              <td className={`${s.num} ${s.mono} ${s.strong}`}>{fixed4(m.row.skill)}</td>
                              <td className={`${s.num} ${s.mono} ${s.wide}`}>
                                {m.row.validDocs}/{m.row.docs}
                              </td>
                              <td className={`${s.num} ${s.mono} ${s.wide}`}>
                                {m.row.medianLatencyS === null ? "·" : `${m.row.medianLatencyS.toFixed(1)} s`}
                              </td>
                              <td className={`${s.num} ${s.mono}`}>{pct(m.share)}</td>
                            </tr>
                          );
                        })}
                      </tbody>
                    ))}
                  </table>
                  <p className={s.winFoot}>
                    <Link className={s.tlink} href="/leaderboard">
                      The full leaderboard
                    </Link>
                    <span>
                      {board.data.rows.length} miners ·{" "}
                      {outside.length === 0 ? "all ours" : `${outside.length} outside miner${outside.length === 1 ? "" : "s"}`}
                    </span>
                  </p>
                </div>
              ) : (
                <VpsDown url={board.url} reason={board.ok ? "" : board.reason} />
              )}
            </div>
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
                  <dt>How it does on real receipts</dt>
                  <dd>
                    Worse. On {realReceipts.receipts} photographs of real receipts from Indonesia, checked once on 22 December 2026, our
                    two miners score {realReceipts.vlmB.real} and {realReceipts.vlm.real}, against {realReceipts.vlmB.generated} and{" "}
                    {realReceipts.vlm.generated} on generated ones.{" "}
                    <a className={s.tlink} href={doc("docs/evidence/cord/README.md")}>
                      The method and its limits
                    </a>
                  </dd>
                </div>
              </dl>
              <p className={s.note}>
                Path to revenue: {revenuePath(gateway)}. No firm has agreed to a pilot yet. Figures and sources in the{" "}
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
                      <td className={s.mono}>{v}</td>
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

        <section className={s.record} aria-labelledby="h-record">
          <div className={`container ${s.grid} ${s.recordGrid}`}>
            <div className={s.recordLeft}>
              <h2 id="h-record">The validator audits itself</h2>
              <p className={s.lead}>After each round it recomputes the public files as a stranger would, and stamps the round.</p>
              <p className={s.zero}>
                <b>{index.ok ? mismatches : "·"}</b>
                <span>
                  <code>MISMATCH</code>
                  {range ? ` in ${range.toLowerCase()}` : " shown"}
                </span>
              </p>
              <div className={s.actions}>
                <Link className={s.tlink} href="/verify">
                  How to recompute one
                </Link>
                <Link className={s.tlink} href={`/rounds/${specimen.round}`}>
                  Open round {specimen.round}
                </Link>
              </div>
            </div>
            <div className={s.recordRight}>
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
              <table className={s.tally}>
                <caption>
                  The whole record, read {RECORD_AT.date} at round {RECORD_AT.round}
                </caption>
                <tbody>
                  <tr>
                    <th scope="row">Not checked</th>
                    <td>
                      {RECORD_AT.firstRound} to {RECORD_AT.checkedFrom - 1}, before the checker existed
                    </td>
                    <td className={s.num}>{RECORD_AT.checkedFrom - RECORD_AT.firstRound}</td>
                  </tr>
                  <tr>
                    <th scope="row">Recomputed, MATCH</th>
                    <td>
                      {RECORD_AT.checkedFrom} to {RECORD_AT.round}
                    </td>
                    <td className={s.num}>{RECORD_AT.round - RECORD_AT.checkedFrom + 1}</td>
                  </tr>
                  <tr className={s.total}>
                    <th scope="row">Published, no gap</th>
                    <td>
                      {RECORD_AT.firstRound} to {RECORD_AT.round}
                    </td>
                    <td className={s.num}>{RECORD_AT.round - RECORD_AT.firstRound + 1}</td>
                  </tr>
                </tbody>
              </table>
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
              <p className={s.note}>
                Live: {matches} MATCH of the newest {live.cells.length} rounds. The self-check reads only the newest 48 rounds, so the
                whole record above is dated.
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
                      {answering.slice(0, 2).map((r) => (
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
                  The board is open: in rounds {outsideRun[0]} to {outsideRun[1]}, a miner we do not run held more of the
                  weight than all of ours together. It has given no valid answer since round{" "}
                  {outsideRecord.last_round_with_a_valid_answer}, as of round {outsideRecord.newest_round}.{" "}
                  <a className={s.tlink} href={doc("docs/evidence/outside-miner/README.md")}>
                    Its record
                  </a>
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

        <section className={s.evidence} aria-labelledby="h-evidence">
          <div className="container">
            <div className={`${s.headblock} ${s.headSplit}`}>
              <h2 id="h-evidence">The record, row by row</h2>
              <p className={s.lead}>Every row opens where it came from.</p>
            </div>
            <table className={s.ledger}>
              <caption className="visually-hidden">Ledgerline evidence, testnet netuid 697</caption>
              <thead>
                <tr>
                  <th scope="col">Record</th>
                  <th scope="col">Value</th>
                  <th scope="col" className={s.src}>
                    Source
                  </th>
                </tr>
              </thead>
              <tbody>
                {index.ok && first !== null && (
                  <tr>
                    <th scope="row">
                      Rounds published<small>live</small>
                    </th>
                    <td className={s.v}>
                      <b>
                        {first} to {live.newestRound}
                      </b>
                      <small>{published} rounds, 8 documents each</small>
                    </td>
                    <td className={s.src}>
                      <a className={s.tlink} href={`${dataUrl()}/rounds/index.json`}>
                        index.json
                      </a>
                    </td>
                  </tr>
                )}
                {board.ok && top && (
                  <tr>
                    <th scope="row">
                      Top skill<small>uid {top.uid}, round {board.data.round}</small>
                    </th>
                    <td className={s.v}>
                      <b>{fixed4(top.skill)}</b>
                      <small>
                        {top.validDocs}/{top.docs} valid
                        {top.medianLatencyS !== null && `, ${top.medianLatencyS.toFixed(1)} s median`}
                      </small>
                    </td>
                    <td className={s.src}>
                      <Link className={s.tlink} href="/leaderboard">
                        Leaderboard
                      </Link>
                    </td>
                  </tr>
                )}
                <tr>
                  <th scope="row">
                    One cluster of five<small>uid 11 with copies 8, 9, 10, 13</small>
                  </th>
                  <td className={s.v}>
                    <b>1 share</b>
                    <small>from round {after.round}, with the noisy copy linked</small>
                  </td>
                  <td className={s.src}>
                    <Link className={s.tlink} href={`/rounds/${after.round}`}>
                      Round {after.round}
                    </Link>
                  </td>
                </tr>
                <tr>
                  <th scope="row">
                    Emission moved by one link<small>rounds {before.round} to {after.round}</small>
                  </th>
                  <td className={s.v}>
                    <b>{moved} points</b>
                    <small>to our second honest miner</small>
                  </td>
                  <td className={s.src}>
                    <a className={s.tlink} href={doc("docs/evidence/plan7/replay.md")}>
                      Replay notes
                    </a>
                  </td>
                </tr>
                <tr>
                  <th scope="row">
                    Gateway<small>
                      <code>POST /v1/extract</code>
                    </small>
                  </th>
                  <td className={s.v}>
                    <b>{gatewayWord(gateway)}</b>
                    {gateway.state === "open" && <small>{gateway.health.trustedMiners} trusted miners</small>}
                  </td>
                  <td className={s.src}>
                    <Link className={s.tlink} href="/try">
                      Try an invoice
                    </Link>
                  </td>
                </tr>
                <tr>
                  <th scope="row">Demo video</th>
                  <td className={s.v}>
                    <b>{VIDEO_LENGTH}</b>
                  </td>
                  <td className={s.src}>
                    <a className={s.tlink} href={VIDEO_LINK}>
                      {VIDEO_URL !== "" ? "YouTube" : "Video file"}
                    </a>
                  </td>
                </tr>
              </tbody>
            </table>
          </div>
        </section>

        <section className={s.close} aria-labelledby="h-close">
          <div className={`container ${s.grid} ${s.closeGrid}`}>
            <div className={s.closeLeft}>
              <h2 id="h-close">Run a miner, or check ours</h2>
              <p className={s.lead}>One uv command fetches a round&apos;s files and recomputes them. No checkout, no wallet.</p>
              <div className={s.actions}>
                <a className={`${s.btn} ${s.primary}`} href={MINING_URL}>
                  Run a miner
                </a>
                <Link className={s.btn} href="/verify">
                  Recompute a round
                </Link>
              </div>
              <p className={s.limits}>
                Testnet only, netuid 697, unaudited. Register with test TAO, and upload only documents you can share.
              </p>
            </div>
            <div className={`${s.cmds} notebook`}>
              <div className={s.cmdsHead}>
                <b>Two commands</b>
                <span>Linux, macOS or WSL2</span>
              </div>
              <div className={s.cmd}>
                <div className={s.cmdTop}>
                  <b>Recompute round {specimen.round}</b>
                  <CopyButton text={verifyCommand(specimen.round)} label={`the verify command for round ${specimen.round}`} />
                </div>
                <pre>
                  <code>{verifyCommand(specimen.round)}</code>
                </pre>
                <p className={s.note}>
                  Add <code>--chain</code> to check the commitment and the drand pulse too.
                </p>
              </div>
              <div className={s.cmd}>
                <div className={s.cmdTop}>
                  <b>Run a miner</b>
                  <CopyButton text={MINER_COMMAND} label="the command that sets up a miner" />
                </div>
                <pre>
                  <code>{MINER_COMMAND}</code>
                </pre>
                <p className={s.note}>
                  It asks before it registers. <a className={s.tlink} href="/miner.sh">Read the script</a> first.
                </p>
              </div>
            </div>
          </div>
        </section>
      </main>
      <SiteFooter />
    </>
  );
}
