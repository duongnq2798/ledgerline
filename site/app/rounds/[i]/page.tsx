import type { Metadata } from "next";
import { notFound } from "next/navigation";
import { AsOf } from "@/components/AsOf";
import { CommandBlock } from "@/components/CommandBlock";
import { HashChain } from "@/components/HashChain";
import { PageHead } from "@/components/PageHead";
import { SiteFooter } from "@/components/SiteFooter";
import { SiteHeader } from "@/components/SiteHeader";
import { Stamp } from "@/components/Stamp";
import { VpsDown } from "@/components/VpsDown";
import { dataUrl, vpsUrl } from "@/lib/config";
import { formatUtc } from "@/lib/format";
import { downloadRecipe, logName, stem, verifyCommand } from "@/lib/judge";
import { getRoundIndex, getStamp } from "@/lib/vps";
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
        <main id="main" className="wrap">
          <PageHead title={`Round ${i}`} />
          <VpsDown url={index.url} reason={index.reason} />
        </main>
        <SiteFooter />
      </>
    );
  }
  const entry = index.data.entries.find((e) => e.round === i);
  if (!entry) notFound(); // not published: no per-round file is fetched
  const prev = index.data.entries.find((e) => e.round === i - 1);
  const { stamp, basis, check, checked, fetchedAt } = await getStamp(index.data, i);
  const rounds = index.data.entries.map((e) => e.round);
  const base = vpsUrl();

  return (
    <>
      <SiteHeader current="rounds" />
      <main id="main" className="wrap">
        <PageHead title={`Round ${i}`}>
          Ended at block {entry.endBlock}. Its log is public, and this is what the validator&apos;s
          self-check says about it.
        </PageHead>
        <section className="section" aria-label="Self-check">
          <div className={s.top}>
            <Stamp
              round={i}
              word={stamp.word}
              label={basis === "unconfirmed" ? "NOT CONFIRMED" : undefined}
              sha={entry.sha256}
              large
            />
            <div className={s.side}>
              <p>{stamp.detail}.</p>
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
            </div>
          </div>
        </section>
        {check && (
          <section className="section" aria-labelledby="run">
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
            The files come through this site&apos;s CDN; the validator serves the same files at{" "}
            <code>{base}</code>.
          </p>
          <p className="small muted">
            Raw files: <a href={`${dataUrl()}/rounds/${logName(i)}`}>{logName(i)}</a> and the validator&apos;s
            own page, <a href={`${base}/rounds/${stem(i)}.html`}>{stem(i)}.html</a>.
          </p>
        </section>
      </main>
      <SiteFooter />
    </>
  );
}
