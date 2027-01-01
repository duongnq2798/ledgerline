import type { Metadata } from "next";
import { notFound } from "next/navigation";
import { AsOf } from "@/components/AsOf";
import { CommandBlock } from "@/components/CommandBlock";
import { HashChain } from "@/components/HashChain";
import { MarksTable } from "@/components/home/Story";
import { Results } from "@/components/rounds/Results";
import { RoundHead, SheetHead } from "@/components/rounds/RoundHead";
import { SiteFooter } from "@/components/SiteFooter";
import { SiteHeader } from "@/components/SiteHeader";
import { Stamp, StampWordTag } from "@/components/Stamp";
import { VpsDown } from "@/components/VpsDown";
import { dataUrl, vpsUrl } from "@/lib/config";
import { roles } from "@/lib/content";
import { exhibit } from "@/lib/exhibit";
import { formatUtc } from "@/lib/format";
import { downloadRecipe, logName, stem, verifyCommand } from "@/lib/judge";
import { getRoundFacts, getRoundIndex, getStamp } from "@/lib/vps";
import s from "./round.module.css";

export const revalidate = 60;

type Props = { params: Promise<{ i: string }> };

/** A round number as the site writes it: 1 to 999999999, no sign, no leading zero. */
const ROUND = /^[1-9]\d{0,8}$/;

/** No round is built ahead: each is rendered on its first visit, then cached like every page
 * (the documented way to get that is an empty list). Building 48 rounds ahead made one build
 * send over 600 requests to the VPS, as parallel workers each refreshed the check files. */
export async function generateStaticParams(): Promise<{ i: string }[]> {
  return [];
}

export async function generateMetadata({ params }: Props): Promise<Metadata> {
  const { i } = await params;
  return { title: ROUND.test(i) ? `Round ${i}` : "Round" };
}

export default async function RoundPage({ params }: Props) {
  const { i: raw } = await params;
  if (!ROUND.test(raw)) notFound(); // before any request: a random id costs the VPS nothing
  const i = Number(raw);
  const index = await getRoundIndex();
  if (!index.ok) {
    return (
      <>
        <SiteHeader current="rounds" />
        <main id="main">
          <RoundHead title={`Round ${i}`} />
          <div className="wrap">
            <VpsDown url={index.url} reason={index.reason} />
          </div>
        </main>
        <SiteFooter />
      </>
    );
  }
  const entry = index.data.entries.find((e) => e.round === i);
  if (!entry) notFound(); // not published: no per-round file is fetched
  const prev = index.data.entries.find((e) => e.round === i - 1);
  const { stamp, basis, check, checked, fetchedAt } = await getStamp(index.data, i);
  const worked = i === exhibit.round; // the round the home page follows, with its own table
  // A check whose log could not be read, or is not the indexed one, has no facts to ask for.
  const facts = checked && basis === "unconfirmed" ? null : await getRoundFacts(entry);
  const rounds = index.data.entries.map((e) => e.round);
  const base = vpsUrl();
  const label = basis === "unconfirmed" ? "NOT CONFIRMED" : undefined;
  const pressed = <Stamp round={i} word={stamp.word} label={label} sha={entry.sha256} large />;

  return (
    <>
      <SiteHeader current="rounds" />
      <main id="main">
        {worked ? (
          <SheetHead title={`Round ${i}`} stamp={stamp.word === "MATCH" ? undefined : pressed}>
            <p>
              The round the home page follows: its document {exhibit.page} of {exhibit.pages}, marked against the exact truth. The round
              ended at block {entry.endBlock}, and its log is public.
            </p>
            <p className={s.verdict}>
              {stamp.word === "MATCH" && <StampWordTag word={stamp.word} />} {stamp.detail}.
            </p>
          </SheetHead>
        ) : (
          <RoundHead title={`Round ${i}`} stamp={pressed}>
            <p>Ended at block {entry.endBlock}. Its log is public, and the stamp is what the validator&rsquo;s self-check says about it.</p>
            <p className={s.verdict}>{stamp.detail}.</p>
          </RoundHead>
        )}
        <div className="wrap">
          {worked && (
            <section className={`section ${s.marks}`} aria-labelledby="results">
              <div>
                <h2 id="results">Three answers to this page</h2>
                <p>
                  The four values are marked on the page. The score counts all {exhibit.values} printed values, and a wrong one can
                  cost more than a blank.
                </p>
              </div>
              <MarksTable />
            </section>
          )}
          {facts && (
            <section className="section" aria-labelledby={worked ? "scores" : "results"}>
              <h2 id={worked ? "scores" : "results"}>{worked ? `What the miners scored on all ${exhibit.pages} documents` : "What the miners scored"}</h2>
              <Results facts={facts} roles={roles} />
            </section>
          )}
          <div className={`section ${s.pair}`}>
            <section aria-labelledby="hashes">
              <h2 id="hashes">Hashes</h2>
              <HashChain entry={entry} prev={prev} />
              <p className="muted small">
                Each log records the sha256 of the one before it, and recompute checks that link. The sha256 shown for a log is of its uncompressed JSON; the <code>log_sha256</code> in the check file is the hash of the <code>.json.gz</code> file as published, so the two differ by design.
                <span className="line">
                  From {index.url}, <AsOf at={index.fetchedAt} />
                </span>
                <span className="line">
                  {fetchedAt ? (
                    checked ? (
                      <>
                        Self-check from {base}/rounds/{stem(i)}.check.json, <AsOf at={fetchedAt} />
                      </>
                    ) : (
                      <>
                        No self-check file at {base}/rounds/{stem(i)}.check.json, <AsOf at={fetchedAt} />
                      </>
                    )
                  ) : (
                    <>Self-check from {base}/rounds/{stem(i)}.check.json: not read.</>
                  )}
                </span>
              </p>
            </section>
            {check && (
              <section aria-labelledby="run">
                <h2 id="run">The self-check run</h2>
                <dl className={s.facts}>
                  <dt>Result</dt>
                  <dd>
                    {check.counts.ok} ok, {check.counts.skip} skipped, {check.counts.fail} failed (exit{" "}
                    {check.exitCode ?? "none"})
                  </dd>
                  <dt>Skipped, not counted as passed</dt>
                  <dd>{check.skipped.join(", ") || "none"}</dd>
                  <dt>Failed</dt>
                  <dd>{check.failed.join(", ") || "none"}</dd>
                  <dt>Checked at</dt>
                  <dd>{formatUtc(check.checkedAt)}</dd>
                  <dt>Duration</dt>
                  <dd>{check.durationS} s, attempt {check.attempts}</dd>
                  <dt>Tool</dt>
                  <dd>
                    ledgerline {check.tool.ledgerline} at commit <code>{check.tool.codeSha}</code>
                  </dd>
                  <dt>Command</dt>
                  <dd>
                    <code>{check.command.join(" ")}</code>
                  </dd>
                </dl>
              </section>
            )}
          </div>
          <section className="section" aria-labelledby="yourself">
            <h2 id="yourself">Check it yourself</h2>
            <CommandBlock
              caption={`Round ${i}: one command downloads its files, checks them and recomputes the scores. It needs uv, no wallet and no checkout.`}
              text={verifyCommand(i)}
              copyLabel={`the command for round ${i}`}
            />
            <details className={s.byHand}>
              <summary>Do the same step by step, against the chain</summary>
              <CommandBlock
                caption={`Round ${i}: download this log, the rounds it depends on and the index, then recompute against the chain`}
                text={downloadRecipe(i, rounds, dataUrl())}
                copyLabel={`the commands for round ${i}`}
              />
            </details>
            <p className="small muted">
              The files come through this site&rsquo;s CDN; the validator serves the same files at{" "}
              <code>{base}</code>.
            </p>
            <p className="small muted">
              Raw files: <a href={`${dataUrl()}/rounds/${logName(i)}`}>{logName(i)}</a> and the validator&rsquo;s
              own page, <a href={`${base}/rounds/${stem(i)}.html`}>{stem(i)}.html</a>.
            </p>
          </section>
        </div>
      </main>
      <SiteFooter />
    </>
  );
}
