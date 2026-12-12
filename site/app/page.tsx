import Link from "next/link";
import { CommandBlock } from "@/components/CommandBlock";
import n from "@/components/Notice.module.css";
import { MatchStrip } from "@/components/MatchStrip";
import { Provenance } from "@/components/Provenance";
import { Receipt } from "@/components/Receipt";
import { RoundFlow } from "@/components/RoundFlow";
import { SectionHead } from "@/components/SectionHead";
import { ShareBar } from "@/components/ShareBar";
import { SiteFooter } from "@/components/SiteFooter";
import { SiteHeader } from "@/components/SiteHeader";
import { StatusChip } from "@/components/StatusChip";
import { VpsDown } from "@/components/VpsDown";
import { REPO_URL, repoPublic, VIDEO_URL, vpsUrl } from "@/lib/config";
import { shareStory, specimen } from "@/lib/content";
import { homeLive, receiptVerdictFor } from "@/lib/home";
import { verifyCommand } from "@/lib/judge";
import { transcript, transcriptText } from "@/lib/transcript";
import { getGateway, getLeaderboard, getRecentStamps, getRoundIndex, getStamp } from "@/lib/vps";
import { copiesInCluster, floorsAtZero, floorsInOneCluster, revenuePath, selfCheckTitle, wrongFieldsText } from "@/lib/words";
import s from "./home.module.css";

export const revalidate = 60;

/** docs/evidence/plan7/replay.md: from round 133 the noisy miner is in vlm's cluster by an llr
 * link only (also README.md, "How it works"). */
const NOISY_LINKED_FROM = 133;
const doc = (path: string) => `${REPO_URL}/blob/main/${path}`;

function NoRounds() {
  return (
    <div className={n.notice} role="status">
      <p className={n.title}>No round has been published yet</p>
      <p className="small">The validator&apos;s files are reachable, but rounds/index.json lists no rounds. This page tries again about once a minute.</p>
    </div>
  );
}

export default async function Home() {
  const [board, index, gateway] = await Promise.all([getLeaderboard(), getRoundIndex(), getGateway()]);
  const stamps = index.ok ? await getRecentStamps(index.data) : [];
  const live = homeLive({ base: vpsUrl(), board, index, gateway, stamps });
  // The specimen is committed data and renders either way; only its corner stamp is live.
  const entry = index.ok ? index.data.entries.find((e) => e.round === specimen.round) : undefined;
  const st = index.ok && entry ? (stamps.find((x) => x.round === specimen.round) ?? (await getStamp(index.data, specimen.round))) : null;
  const verdict = receiptVerdictFor(specimen.round, index, st);
  const pub = repoPublic();
  const copies = copiesInCluster(shareStory.before);
  const floors = floorsAtZero(shareStory.after);
  const floorCluster = floorsInOneCluster(shareStory.after);
  const verdictWord = verdict.kind === "stamp" ? (verdict.label ?? verdict.word) : null;

  return (
    <>
      <SiteHeader current="home" />
      <main id="main" className="wrap">
        <section className={s.hero} aria-labelledby="receipt">
          <div className={s.head}>
            <SectionHead as="h1" id="receipt" title="Every score has a receipt." />
          </div>
          <div className={s.copy}>
            <p className={`lead ${s.lede}`}>Invoice and receipt extraction, scored against known answers that anyone can recompute.</p>
            <div className={s.actions}>
              <Link className={s.primary} href="/verify">
                Recompute a round
              </Link>
              {pub && (
                <a className={s.secondary} href={REPO_URL}>
                  GitHub
                </a>
              )}
            </div>
            {live.chip && (
              <div className={s.chip}>
                <StatusChip round={live.chip.round} word={live.chip.word} href={`/rounds/${live.chip.round}`} fetchedAt={live.chip.fetchedAt} />
              </div>
            )}
            <p className={s.explain}>
              The receipt: a document from round {specimen.round}, what miner uid {specimen.miner.uid} read from it, and the truth the
              validator generated it from. {wrongFieldsText(specimen.fields)}
            </p>
          </div>
          <div className={s.specimen}>
            <Receipt specimen={specimen} verdict={verdict} />
          </div>
        </section>

        <section className="section" aria-labelledby="self-check">
          <SectionHead id="self-check" title={selfCheckTitle(live.verdicts)} />
          <p className="measure">
            After a round&apos;s log is published, the validator replays it with <code>ledgerline recompute</code> and records
            the verdict. One cell per round, oldest first; each opens its round. This is the validator checking itself: the
            command at the end of this page lets you check it.
          </p>
          {index.ok ? (
            live.cells.length > 0 ? (
              <MatchStrip cells={live.cells} />
            ) : (
              <NoRounds />
            )
          ) : (
            <VpsDown url={index.url} reason={index.reason} />
          )}
          {live.figures.length > 0 && (
            <dl className={s.figures}>
              {live.figures.map((f) => (
                <div className={s.figure} key={f.label}>
                  <dt>{f.label}</dt>
                  <dd className={s.value}>{f.value}</dd>
                  {f.note && <dd className={s.note}>{f.note}</dd>}
                </div>
              ))}
            </dl>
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
        </section>

        <section className="section" aria-labelledby="round">
          <SectionHead id="round" title="How a round works" />
          <p className="measure">
            Round {specimen.round}, the receipt&apos;s round, with its real values. A round runs about every 30 minutes.
          </p>
          <RoundFlow specimen={specimen} verdict={verdictWord} />
        </section>

        <section className="section" aria-labelledby="gaming">
          <SectionHead id="gaming" title="What stops gaming" />
          <p className="measure">
            Hotkeys linked by a rule form one cluster, and a cluster is paid as one miner: its members split one share. Every
            published round&apos;s clusters are recomputed with the rest of the round.
          </p>
          <table className={s.mechanism} role="table">
            <caption className="visually-hidden">Attacks, the rule that answers each, and the live evidence</caption>
            <thead className={s.mechHead}>
              <tr role="row">
                <th scope="col" role="columnheader">Attack</th>
                <th scope="col" role="columnheader">Defence</th>
                <th scope="col" role="columnheader">Live evidence</th>
              </tr>
            </thead>
            <tbody>
              <tr role="row">
                <th scope="row" role="rowheader">Exact copy</th>
                <td role="cell" data-label="Defence">Identity rule: answers at least 90% identical on at least 20 shared documents.</td>
                <td role="cell" data-label="Evidence">
                  {copies === null ? "Not in the committed rounds." : `vlm and ${copies} copies form one cluster (round ${shareStory.before.round}), though each copier has its own coldkey.`}
                </td>
              </tr>
              <tr role="row">
                <th scope="row" role="rowheader">Noisy copy</th>
                <td role="cell" data-label="Defence">LLR link on shared rare mistakes, at <code>τ = ln 1000</code>.</td>
                <td role="cell" data-label="Evidence">
                  <a href={doc("docs/evidence/plan7/replay.md")}>noisy linked from round {NOISY_LINKED_FROM}</a>, by that link alone.
                </td>
              </tr>
              <tr role="row">
                <th scope="row" role="rowheader">Shared coldkey</th>
                <td role="cell" data-label="Defence">Hard link: hotkeys on one coldkey are one cluster.</td>
                <td role="cell" data-label="Evidence">
                  {floorCluster === null ? (
                    `The floor miners are not in one cluster in round ${shareStory.after.round}.`
                  ) : (
                    <>
                      <a href={doc("docs/evidence/plan3/task15-step2.txt")}>The {floorCluster} floor miners share one coldkey</a> and form
                      one cluster (round {shareStory.after.round}).
                    </>
                  )}
                </td>
              </tr>
              <tr role="row">
                <th scope="row" role="rowheader">Floor or spam answers</th>
                <td role="cell" data-label="Defence">Skill is measured above the validator&apos;s own OCR baseline; at or below it, skill is 0.</td>
                <td role="cell" data-label="Evidence">
                  {floors} floor miners get a 0% share (round {shareStory.after.round}).
                </td>
              </tr>
            </tbody>
          </table>
          <ShareBar story={shareStory} />
          <p className={`measure small ${s.limit}`}>
            The limit: copies of a near-perfect miner with small changes are often linked by neither rule.{" "}
            <a href={doc("docs/sim/results.md")}>Simulator results</a>
          </p>
        </section>

        <section className="section" aria-labelledby="market">
          <SectionHead id="market" title="Why it matters" />
          <dl className={s.market}>
            <div className={s.entry}>
              <dt>Who keys documents by hand</dt>
              <dd>
                Vietnam&apos;s domestic e-invoices already come as XML. Documents without it are still keyed by hand: foreign
                suppliers&apos; commercial invoices and packing lists, typed into customs declarations, and retail receipts and
                foreign SaaS invoices, typed into MISA or Fast by accounting-service firms. Vietnam has more than 45,000
                logistics firms, more than 5,000 international forwarders and 912 qualified tax-agent firms.
              </dd>
            </div>
            <div className={s.entry}>
              <dt>First customers</dt>
              <dd>
                Our assumption: accounting-service firms and tax agents in Vietnam, who pay per page against staff time, and SME
                forwarders and customs brokers, who pay per shipment. A pilot with 1–2 accounting firms and 1 forwarder (planned);
                no firm has agreed yet.
              </dd>
            </div>
            <div className={s.entry}>
              <dt>Why a buyer wants a recomputable figure</dt>
              <dd>
                The only Vietnamese vendor accuracy figure we found is a marketing &ldquo;up to 98%&rdquo;. Here every
                miner&apos;s accuracy is re-measured every 30 minutes on documents with known answers, and anyone can recompute it.
              </dd>
            </div>
          </dl>
          <p className={s.path}>
            Path to revenue: {revenuePath(gateway)}
          </p>
          <p className="small muted measure">
            From the <a href={doc("docs/pitch.md")}>go-to-market pitch</a>, which cites a source for each figure.
          </p>
        </section>

        <section className="section" aria-labelledby="verify">
          <SectionHead id="verify" title="Check a round on your machine" />
          <CommandBlock
            caption={
              live.newestRound === null
                ? "Downloads the newest round's log and the rounds recompute reads from this site, checks each file's sha256, then recomputes it. Needs uv."
                : `Round ${live.newestRound}: downloads its log and the rounds recompute reads from this site, checks each file's sha256, then recomputes it. Needs uv.`
            }
            text={verifyCommand(live.newestRound)}
            copyLabel={live.newestRound === null ? "the verify command" : `the verify command for round ${live.newestRound}`}
          />
          <CommandBlock
            caption={`Output, round ${transcript.round}, ${transcript.time} UTC`}
            text={transcriptText()}
            copyLabel={`the output of round ${transcript.round}`}
            kind="output"
          />
          <p className="small muted measure">
            On Linux/macOS, add <code>--chain</code> to also check the validator&apos;s identity, the seed&apos;s
            hash-chain commitment and the drand pulse the chain stores.{" "}
            <Link href="/verify">What each check means</Link>
          </p>
        </section>

        <section className={s.closing} aria-label="Recompute it yourself">
          <Link className={s.closingLink} href="/verify">
            {live.newestRound === null ? "Recompute a round yourself" : `Recompute round ${live.newestRound} yourself`}{" "}
            <span aria-hidden="true">→</span>
          </Link>
          {(pub || VIDEO_URL !== "") && (
          <div className={s.actions}>
            {pub && (
              <>
                <a className={s.secondary} href={REPO_URL}>
                  GitHub
                </a>
                <a className={s.secondary} href={`${REPO_URL}#readme`}>
                  README
                </a>
              </>
            )}
            {VIDEO_URL !== "" && (
              <a className={s.secondary} href={VIDEO_URL}>
                Demo video
              </a>
            )}
          </div>
          )}
        </section>
      </main>
      <SiteFooter />
    </>
  );
}
