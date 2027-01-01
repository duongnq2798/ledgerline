import type { Metadata } from "next";
import Link from "next/link";
import { MinerDesk } from "@/components/MinerDesk";
import { PageHead } from "@/components/PageHead";
import { SiteFooter } from "@/components/SiteFooter";
import { SiteHeader } from "@/components/SiteHeader";
import { MINING_URL, REPO_URL } from "@/lib/config";
import { COMPARED, DOCS, PAY, ours, score3 } from "@/lib/miner-desk";
import s from "./page.module.css";

export const metadata: Metadata = {
  title: "Score an answer",
  description: "Correct a real miner’s answer to a published document and score it by the validator’s own rules.",
};

const code = (path: string) => `${REPO_URL}/blob/main/${path}`;
const mean = PAY.scores.reduce((a, b) => a + b, 0) / PAY.scores.length;

export default function BeTheMiner() {
  return (
    <>
      <SiteHeader current="miner" />
      <main id="main" className="wrap">
        <PageHead title="Score an answer">
          Read a document, fix a real miner&rsquo;s answer to it, and see what the validator would score yours.
        </PageHead>

        <noscript>
          <p className="small muted">The buttons here need JavaScript.</p>
        </noscript>
        <MinerDesk />
        <p className={`small muted ${s.source}`}>
          The documents are generated, so the truth is known. They are document {DOCS[0]!.doc_index} of{" "}
          <Link href={`/rounds/${DOCS[0]!.round}`}>round {DOCS[0]!.round}</Link> and document {DOCS[1]!.doc_index} of{" "}
          <Link href={`/rounds/${DOCS[1]!.round}`}>round {DOCS[1]!.round}</Link>, counted from 0. Both rounds are closed and
          published, and ran formula <code>{DOCS[0]!.formula}</code>. Your answer is scored in your browser and sent nowhere. The page repeats{" "}
          <a href={code("ledgerline/score/document.py")}>the validator&rsquo;s scoring code</a> in TypeScript, and{" "}
          <a href={code("tests/test_site_score.py")}>a test</a> compares the two on {COMPARED} answers.
        </p>

        <section className="section" aria-labelledby="pay">
          <h2 id="pay">From a score to pay</h2>
          <p className="muted">
            One document is not a payday. This is how round {PAY.round} went for uid {PAY.uid}, the miner whose answer you started from. It is one of ours: we run {ours(DOCS[0]!)} of the round&rsquo;s {DOCS[0]!.standings.length} miners.
          </p>
          <ol className={s.steps}>
            <li>
              <b className={s.figure}>{mean.toFixed(3)}</b>
              <div>
                <h3>Eight documents make a round</h3>
                <p>Every miner reads the same eight. uid {PAY.uid} scored {PAY.scores.map(score3).join(", ")}: the wrong digit is the third.</p>
              </div>
            </li>
            <li>
              <b className={s.figure}>{PAY.average.toFixed(3)}</b>
              <div>
                <h3>Rounds make an average</h3>
                <p>The newest round counts for a tenth of it, so one good or bad round moves it little.</p>
              </div>
            </li>
            <li>
              <b className={s.figure}>{PAY.skill.toFixed(3)}</b>
              <div>
                <h3>Only what beats the baseline counts</h3>
                <p>
                  The validator runs its own OCR on the same documents, and that averages {PAY.baseline.toFixed(3)}. Skill is how much of
                  the gap from there to a perfect 1 the miner closes.
                </p>
              </div>
            </li>
            <li>
              <b className={s.figure}>{(PAY.weight * 100).toFixed(1)}%</b>
              <div>
                <h3>Skill decides the weight</h3>
                <p>
                  The top miner takes 40% first, and keeps it until another beats it by a clear margin. Then all of them, the top one included, share the other 60% by skill cubed. Hotkeys that
                  answer alike are grouped and share one weight. This is uid {PAY.uid}&rsquo;s part of the miners&rsquo; weight in that round.
                </p>
              </div>
            </li>
          </ol>
          <p>
            The exact rules are in <Link href="/docs/scoring">Scoring and pay</Link>. A real miner sees only the image, has 20 seconds for
            each document, and learns its score when the round is published.
          </p>
          <p>
            <a className={s.cta} href={MINING_URL}>
              Run a miner
            </a>
          </p>
        </section>
      </main>
      <SiteFooter />
    </>
  );
}
