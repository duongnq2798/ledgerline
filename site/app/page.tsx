import Link from "next/link";
import { CommandBlock } from "@/components/CommandBlock";
import { DemoVideo } from "@/components/DemoVideo";
import n from "@/components/Notice.module.css";
import { Glossary, Term } from "@/components/Glossary";
import { MatchStrip } from "@/components/MatchStrip";
import { Provenance } from "@/components/Provenance";
import { Receipt } from "@/components/Receipt";
import { RoundFlow } from "@/components/RoundFlow";
import { SectionHead } from "@/components/SectionHead";
import { ShareBar, ShareLegend } from "@/components/ShareBar";
import { SiteFooter } from "@/components/SiteFooter";
import { SiteHeader } from "@/components/SiteHeader";
import { StatusChip } from "@/components/StatusChip";
import { VpsDown } from "@/components/VpsDown";
import { REPO_URL, VIDEO_FILE, VIDEO_LENGTH, VIDEO_POSTER, VIDEO_URL, vpsUrl } from "@/lib/config";
import { roles, shareStory, specimen } from "@/lib/content";
import { homeLive, receiptVerdictFor } from "@/lib/home";
import { verifyCommand } from "@/lib/judge";
import { gapNote, ownRunCaption, quickTranscript, transcriptText } from "@/lib/transcript";
import { getGateway, getLeaderboard, getRecentStamps, getRoundIndex, getStamp } from "@/lib/vps";
import {
  evidenceRounds, exactCopyEvidence, fleetSentence, floorsAtZero, floorsInOneCluster, receiptExplainer, revenuePath, roundRange,
  selfCheckTitle,
} from "@/lib/words";
import s from "./home.module.css";

export const revalidate = 60;

/** docs/evidence/plan7/replay.md: from round 133 the noisy miner is in vlm's cluster by an llr
 * link only (also README.md, "How it works"). */
const NOISY_LINKED_FROM = 133;
/** The published round-135 log (clusters.links): the perturbed copy's identity link with vlm,
 * 400 shared documents in the 50-round window, 400 canonically identical (README.md, "What round
 * 114 shows", has the same for round 114). */
const PERTURBED_LINK = { round: 135, docs: 400 };
const doc = (path: string) => `${REPO_URL}/blob/main/${path}`;
/** F6: one column name on every width (the phone layout prints it as each cell's label). */
const EVIDENCE = "Evidence (published rounds)";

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
  const live = homeLive({ base: vpsUrl(), roles, board, index, gateway, stamps });
  // The specimen is committed data and renders either way; only its corner stamp is live.
  const entry = index.ok ? index.data.entries.find((e) => e.round === specimen.round) : undefined;
  const st = index.ok && entry ? (stamps.find((x) => x.round === specimen.round) ?? (await getStamp(index.data, specimen.round))) : null;
  const verdict = receiptVerdictFor(specimen.round, index, st);
  const floors = floorsAtZero(shareStory.after);
  const floorCluster = floorsInOneCluster(shareStory.after);
  const verdictWord = verdict.kind === "stamp" ? (verdict.label ?? verdict.word) : null;
  const range = roundRange(live.cells);
  const quick = quickTranscript;

  return (
    <>
      <SiteHeader current="home" />
      <main id="main" className="wrap">
        <section className={s.hero} aria-labelledby="receipt">
          <div className={s.head}>
            <SectionHead as="h1" id="receipt" title="Every score has a receipt." />
          </div>
          <div className={s.copy}>
            <p className={`lead ${s.lede}`}>
              A Bittensor subnet for invoice and receipt extraction: miners compete on generated documents with known answers, and anyone
              can recompute every score.
            </p>
            <div className={s.actions}>
              <Link className={s.primary} href="/verify">
                Verify a round
              </Link>
              {VIDEO_FILE !== "" && (
                <DemoVideo className={s.secondary} src={VIDEO_FILE} poster={VIDEO_POSTER} length={VIDEO_LENGTH} youtube={VIDEO_URL} />
              )}
              <a className={s.secondary} href={REPO_URL}>
                GitHub
              </a>
            </div>
            {live.chip && (
              <div className={s.chip}>
                <StatusChip round={live.chip.round} word={live.chip.word} href={`/rounds/${live.chip.round}`} fetchedAt={live.chip.fetchedAt} newest={live.chip.newest} />
              </div>
            )}
            <p className={s.explain}>{receiptExplainer(specimen, verdict)}</p>
          </div>
          <div className={s.specimen}>
            <Receipt specimen={specimen} verdict={verdict} />
          </div>
        </section>

        <section className="section" aria-labelledby="self-check">
          <SectionHead id="self-check" title={selfCheckTitle(live.verdicts, live.cells.length)} />
          <p className="measure">
            {range && `${range}, oldest first; each cell opens its round. `}After a round&apos;s log is published, the validator
            replays it with <code>ledgerline recompute</code> and records the verdict. This is the validator checking itself;
            the last section shows how you check it.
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

        {/* F14: the defence story right after the strip. F18: the names first; F17: the share bars
            and their meaning lead, then the attack/defence table. */}
        <section className="section" aria-labelledby="gaming">
          <SectionHead id="gaming" title="What stops gaming" />
          <ShareLegend story={shareStory} />
          <p className="measure">{fleetSentence(roles, board.ok ? board.data.rows.map((r) => r.hotkey) : null)}</p>
          <ShareBar story={shareStory} legend={false} specimenRound={specimen.round} />
          <p className="measure">
            <Term k="hotkey">Hotkeys</Term> linked by one of the rules below form one cluster, and its members split the
            cluster&apos;s one share. Every published round&apos;s clusters are recomputed with the rest of the round.
          </p>
          <table className={s.mechanism} role="table">
            <caption className={s.mechCaption}>
              Each attack, the rule that answers it, and the evidence from {evidenceRounds(shareStory, [NOISY_LINKED_FROM])}.
            </caption>
            <thead className={s.mechHead}>
              <tr role="row">
                <th scope="col" role="columnheader">Attack</th>
                <th scope="col" role="columnheader">Defence</th>
                <th scope="col" role="columnheader">{EVIDENCE}</th>
              </tr>
            </thead>
            <tbody>
              <tr role="row">
                <th scope="row" role="rowheader">Exact copy</th>
                <td role="cell" data-label="Defence">
                  {/* ledgerline/score/mechanism.py: identity_share 0.9, identity_min_docs 20, window 50. */}
                  Identity rule: answers at least 90% identical on at least 20 shared documents in the last 50 rounds (8
                  documents a round). Correct answers count too, so two honest miners that are almost never wrong are linked as
                  well and split one share: in the simulator, in every window at a per-field error of 0.5% or less, in 20% at 1%,
                  never at 2% (<a href={doc("docs/sim/results.md#identity-false-links-between-independent-honest-miners")}>simulator
                  results</a>).
                </td>
                <td role="cell" data-label={EVIDENCE}>
                  {exactCopyEvidence(shareStory.before) ?? "Not in the committed rounds."}
                </td>
              </tr>
              <tr role="row">
                <th scope="row" role="rowheader">Noisy copy</th>
                <td role="cell" data-label="Defence">
                  <Term k="LLR">LLR link</Term>: linked when their shared rare mistakes are at least 1,000 times likelier from
                  copying than by chance (<code className={s.nowrap}>τ = ln 1000</code>), with at least 10 such mistakes in the
                  last 50 rounds.
                </td>
                <td role="cell" data-label={EVIDENCE}>
                  <Link href={`/rounds/${NOISY_LINKED_FROM}`}>Noisy linked from round {NOISY_LINKED_FROM}</Link>, by that link
                  alone (<a href={doc("docs/evidence/plan7/replay.md")}>replay notes</a>).
                </td>
              </tr>
              <tr role="row">
                <th scope="row" role="rowheader">Shared coldkey</th>
                <td role="cell" data-label="Defence">
                  Hard link: hotkeys on one <Term k="coldkey">coldkey</Term> are one cluster.
                </td>
                <td role="cell" data-label={EVIDENCE}>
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
                <td role="cell" data-label={EVIDENCE}>
                  {floors} <Term k="floor miner">floor miners</Term> get a 0% share (round {shareStory.after.round}).
                </td>
              </tr>
            </tbody>
          </table>
          <p id="limit" className={`measure small ${s.limit}`}>
            The limit. The live perturbed copy changes only letter case, spacing and Unicode form, which the comparison
            ignores, so it is linked as an exact copy (
            {`${PERTURBED_LINK.docs} of ${PERTURBED_LINK.docs} documents identical in round ${PERTURBED_LINK.round}`}). A copy
            that changes a real value on more than 10% of documents escapes the identity rule; then only the LLR link can catch
            it, from the source&apos;s rare mistakes. vlm makes enough rare mistakes that the noisy copy, which blanks a field, is
            linked. But each of vlm&apos;s rare mistakes that a copy no longer repeats counts against the link: replayed on the
            published logs, a copy of vlm that changes one character in every text field is not linked (LLR 0.52 on 46 shared rare
            mistakes, threshold 6.91). And copies of a miner that is almost never wrong can escape both rules: in the simulator, an
            operator wrong on 0.2% of fields is never linked to its copies, and at 0.5% only some of them are.{" "}
            <a href={doc("docs/sim/results.md#limit-copies-of-a-near-perfect-miner")}>Simulator results and replay</a>
          </p>
          <Glossary keys={["hotkey", "coldkey", "LLR", "floor miner"]} summary="Terms in this section" />
        </section>

        <section className="section" aria-labelledby="round">
          <SectionHead id="round" title="How a round works" />
          <p className="measure">
            The specimen round ({specimen.round}), with its real values. A round runs about every 30 minutes.
          </p>
          <RoundFlow specimen={specimen} verdict={verdictWord} />
          <Glossary keys={["drand", "commit-reveal", "tempo"]} summary="Terms in this section" />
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
                miner&apos;s accuracy is re-measured about every 30 minutes, and anyone can recompute it. The documents are
                generated: each is rendered from known JSON, then kept clean or made to look scanned or photographed, so every
                answer is known exactly. No real photo is scored yet.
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

        {/* F4: the command for the specimen round, with the recorded run of exactly that command. */}
        <section className="section" aria-labelledby="verify">
          <SectionHead id="verify" title={`Verify round ${quick.round} on your machine`} />
          <CommandBlock
            caption={`The specimen round (${quick.round}): downloads its log and the earlier rounds verify reads, from this site, checks each file's sha256, then recomputes the round. Needs uv.`}
            text={verifyCommand(quick.round)}
            copyLabel={`the verify command for round ${quick.round}`}
          />
          <CommandBlock
            caption={ownRunCaption(quick)}
            text={transcriptText(quick)}
            copyLabel={`the output of round ${quick.round}`}
            kind="output"
          />
          <p className="small muted measure">{gapNote("this run")}</p>
          <p className="small muted measure">
            On Linux/macOS, add <code>--chain</code> to also check the validator&apos;s identity, the seed&apos;s
            hash-chain commitment and the drand pulse the chain stores.{" "}
            <Link href="/verify">The full chain check, and what each check means</Link>
          </p>
        </section>

        <section className={s.closing} aria-label="Verify it yourself">
          <Link className={s.closingLink} href="/verify">
            {live.newestRound === null ? "Verify the latest round yourself" : `Verify the latest round (${live.newestRound}) yourself`}{" "}
            <span aria-hidden="true">→</span>
          </Link>
          <div className={s.actions}>
            <a className={s.secondary} href={REPO_URL}>
              GitHub
            </a>
            <a className={s.secondary} href={`${REPO_URL}#readme`}>
              README
            </a>
            <a className={s.secondary} href={VIDEO_URL}>
              Demo on YouTube
            </a>
          </div>
        </section>
      </main>
      <SiteFooter />
    </>
  );
}
