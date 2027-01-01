import type { Metadata } from "next";
import Link from "next/link";
import { AsOf } from "@/components/AsOf";
import { Glossary, Term } from "@/components/Glossary";
import { PageHead } from "@/components/PageHead";
import { SectionHead } from "@/components/SectionHead";
import { ShareBar } from "@/components/ShareBar";
import { SiteFooter } from "@/components/SiteFooter";
import { SiteHeader } from "@/components/SiteHeader";
import { SortableBoard } from "@/components/SortableBoard";
import { VpsDown } from "@/components/VpsDown";
import { boardView } from "@/lib/board";
import { REPO_URL } from "@/lib/config";
import { roles, shareStory } from "@/lib/content";
import { getLeaderboard } from "@/lib/vps";
import { weightsCaption } from "@/lib/words";
import { Leader } from "./Leader";
import s from "./leaderboard.module.css";

export const revalidate = 60;
export const metadata: Metadata = { title: "Leaderboard" };

const REPLAY = "docs/evidence/plan7/replay.md";

export default async function LeaderboardPage() {
  const board = await getLeaderboard();
  const view = board.ok ? boardView(board.data, roles) : null;
  return (
    <>
      <SiteHeader current="leaderboard" />
      <main id="main">
        <div className="wrap">
          <PageHead title="Leaderboard">
            Every miner the validator scored in the latest published round, grouped by cluster. Share is a hotkey&rsquo;s
            part of the weight; skill runs from 0, the validator&rsquo;s own OCR, to 1, every field right.
          </PageHead>
        </div>

        {view && board.ok && <Leader view={view} round={board.data.round} weightsRound={board.data.weightsRound ?? board.data.round} />}

        <div className="wrap">
          {view && board.ok ? (
            <section className="section" aria-labelledby="miners">
              <SectionHead id="miners" title="Miners in the latest published round" />
              <SortableBoard
                name="Miners in the latest published round, grouped by cluster"
                caption={
                  <>
                    <span className={s.line}>
                      Published round {board.data.round}
                      {board.data.dropped > 0 && ` (${board.data.dropped} malformed rows not shown)`}.
                    </span>
                    <span className={s.line}>
                      Rows marked outside miner are run by other people. Every other role is a miner of the Ledgerline team (roles
                      from deploy/supervisord.conf.template).
                    </span>
                    <span className={s.line}>{weightsCaption(board.data)}</span>
                  </>
                }
                groups={view.groups}
                rows={view.rows}
              />
              <p className={`small muted measure ${s.note}`}>
                Share is a hotkey&rsquo;s submitted <Term k="u16">u16</Term> weight over the total; the raw integer is in its hover title and in text for screen readers.
                Weights reach the chain by commit-reveal every third round, and a round&rsquo;s log is published two{" "}
                <Term k="tempo">tempos</Term> later, so this page runs behind the chain on purpose. Each round&rsquo;s seed mixes the validator&rsquo;s hash
                chain, whose anchor is committed on chain, with a <Term k="drand">drand</Term> pulse the chain stores.
              </p>
              <p className={`small muted ${s.note}`}>
                From {board.url}, <AsOf at={board.fetchedAt} />
              </p>
              <Glossary keys={["u16", "tempo", "EMA", "winner pool", "drand"]} />
            </section>
          ) : (
            !board.ok && (
              <div className={s.down}>
                <VpsDown url={board.url} reason={board.reason} />
              </div>
            )
          )}

          <section className={`section ${s.split}`} aria-labelledby="how">
            <SectionHead id="how" title="How to read it" />
            <p className="measure">
              A cluster is a set of hotkeys linked by a shared coldkey or by their answers. It is paid as one miner and its members
              split one share. Copies that match exactly, or that blank fields, are linked and split that share; a copy that adds
              typos to its answers is not linked, a known open limit (<Link href="/docs/mechanism#known-limits">see the limit</Link>).
              The <Term k="winner pool">winner pool</Term> goes to the top cluster.
            </p>
            <p className="measure">
              Skill is a miner&rsquo;s accuracy above the validator&rsquo;s own OCR baseline, kept as an <Term k="EMA">EMA</Term>: 0 is
              no better than the baseline, 1 is every field right with answers inside 8 seconds.
            </p>
          </section>

          <section className="section" aria-labelledby="story">
            <SectionHead id="story" title="What a copy earns" />
            <div className={s.story}>
              <p className="measure">
                A record of rounds {shareStory.before.round} and {shareStory.after.round}, when every paid miner was ours. Today&rsquo;s shares are in the table above.
              </p>
              <ShareBar story={shareStory} />
              <p className={`small measure ${s.storyLink}`}>
                <a href={`${REPO_URL}/blob/main/${REPLAY}`}>Link check and the recompute of round 133</a>
                . Round {shareStory.after.round} has <Link href={`/rounds/${shareStory.after.round}`}>its own page</Link>, with its self-check.
              </p>
            </div>
          </section>
        </div>
      </main>
      <SiteFooter />
    </>
  );
}
