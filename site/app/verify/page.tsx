import type { Metadata } from "next";
import Link from "next/link";
import { AsOf } from "@/components/AsOf";
import { CommandBlock } from "@/components/CommandBlock";
import { PageHead } from "@/components/PageHead";
import { SiteFooter } from "@/components/SiteFooter";
import { SiteHeader } from "@/components/SiteHeader";
import { StampWordTag } from "@/components/Stamp";
import { VpsDown } from "@/components/VpsDown";
import { dataUrl, REPO_URL, repoPublic, vpsUrl } from "@/lib/config";
import { downloadRecipe, WINDOW, windowFrom } from "@/lib/judge";
import { BACKLOG } from "@/lib/verdict";
import { getRoundIndex } from "@/lib/vps";
import s from "./verify.module.css";

export const revalidate = 60;
export const metadata: Metadata = { title: "Verify a round" };

export default async function VerifyPage() {
  const index = await getRoundIndex();
  const newest = index.ok ? index.data.entries.at(-1) : undefined;
  return (
    <>
      <SiteHeader current="verify" />
      <main id="main" className="wrap">
        <PageHead title="Verify a round">
          Every score on this site can be recomputed from the published logs. The validator runs the
          same commands on its own rounds and stamps the result. They need a checkout of the
          Ledgerline repository{repoPublic() ? "" : ", which is not public yet"}.
        </PageHead>
        <section className="section" aria-labelledby="newest">
          <h2 id="newest" className="visually-hidden">
            The commands
          </h2>
          {newest && index.ok ? (
            <CommandBlock
              caption={`The newest published round, ${newest.round} (from rounds/index.json, fetched with this page)`}
              text={downloadRecipe(newest.round, index.data.entries.map((e) => e.round), dataUrl())}
              copyLabel={`the commands for round ${newest.round}`}
            />
          ) : (
            <VpsDown url={index.url} reason={index.ok ? "no published rounds yet" : index.reason} />
          )}
          <p className="small muted">
            The files come through this site&apos;s CDN from the validator&apos;s public files. If they
            do not load, use <code>{vpsUrl()}</code> in place of <code>{dataUrl()}</code>; those are the
            files themselves.
          </p>
          {index.ok && (
            <p className="small muted">
              For another round, open it from <Link href="/rounds">Rounds</Link>. Index{" "}
              <AsOf at={index.fetchedAt} />
            </p>
          )}
          <p className="small">
            {newest ? "Run them" : index.ok ? "This page shows the commands for the newest round once a round is published. They run" : "Once the files are reachable this page shows the commands for the newest round. They run"}{" "}
            on Linux or macOS with Python 3.12, in a checkout of the Ledgerline repository after{" "}
            <code>uv sync --extra chain</code>.
            {newest && (
              <>
                {" "}Without chain access, drop <code className={s.flag}>--chain</code> <code className={s.flag}>--network test</code>{" "}
                <code className={s.flag}>--netuid 697</code> and add <code>--skip-signatures</code>.
              </>
            )}{" "}
            {repoPublic() ? (
              <>
                The code is at <a href={REPO_URL}>{REPO_URL.replace("https://", "")}</a>.
              </>
            ) : (
              <>
                The repository is not public yet; until it is, the validator&apos;s self-check runs these
                commands on each newly published round (the newest {BACKLOG} at any time).
              </>
            )}
          </p>
        </section>

        <section className="section" aria-labelledby="steps">
          <h2 id="steps">What the commands do</h2>
          <ol className={s.steps}>
            <li>
              <h3>Download</h3>
              <p className="muted">
                The round&apos;s log, the published rounds before it back to round i − {WINDOW - 1} (recompute
                reads them for the moving averages and the clusters), round i + 1 once it is
                published, and <code>rounds/index.json</code>, from the validator&apos;s public files.
                {newest && ` For round ${newest.round} that is rounds ${windowFrom(newest.round)} to ${newest.round} (those in the index), then ${newest.round + 1} once it is published.`}
              </p>
            </li>
            <li>
              <h3>Recompute</h3>
              <p className="muted">
                <code>ledgerline recompute</code> regenerates the round&apos;s documents from its seed,
                checks every miner&apos;s signature, rescores every answer and replays the clusters and
                weights. With <code>--chain</code> it also checks the log against the validator&apos;s
                commitment on chain and the drand pulse the chain stores.
              </p>
            </li>
            <li>
              <h3>Compare</h3>
              <p className="muted">
                Each check prints one line: <code>ok</code>, <code>FAIL</code>, or <code>skip</code> with
                the reason it could not run. The last line is the verdict, and the exit code says the
                same: 0 MATCH, 1 MISMATCH, 2 an input or setup error, 3 inconclusive.
              </p>
            </li>
          </ol>
        </section>

        <section className="section" aria-labelledby="words">
          <h2 id="words">What a stamp means</h2>
          <dl className={s.words}>
            <dt>
              <StampWordTag word="MATCH" />
            </dt>
            <dd>
              The validator&apos;s self-check ran recompute on this exact log and every check that ran
              passed. Skipped checks are listed on the round&apos;s page and never count as passed.
            </dd>
            <dt>
              <StampWordTag word="MISMATCH" />
            </dt>
            <dd>The self-check ran on this exact log and at least one check failed; the round page names it.</dd>
            <dt>
              <StampWordTag word="NOT CHECKED" />
            </dt>
            <dd>
              No result for the log&apos;s current bytes: the self-check has not run yet, it has not
              reached a verdict (it tries up to 4 times, 15 minutes apart), or the log changed after it
              ran. The self-check covers only the newest {BACKLOG} published rounds, so an older round
              without a result will not get one. The site never fills this in itself.
            </dd>
            <dt>
              <StampWordTag word="NOT CHECKED" label="NOT CONFIRMED" />
            </dt>
            <dd>
              This site could not confirm which of the above applies: it could not read the check file
              or the log, or the log does not match its entry in the index. It claims nothing either way.
            </dd>
          </dl>
        </section>

        <section className="section" aria-labelledby="late">
          <h2 id="late">Why logs are two tempos late</h2>
          <p className="muted">
            Weights are set with commit-reveal: the chain keeps a validator&apos;s weights hidden for two
            tempos (commit_reveal_period 2, a tempo is 360 blocks). A log holds every score, so
            publishing it sooner would reveal the weights before the chain does. Each log is published
            once 2 tempos (720 blocks) have passed since its round ended.
          </p>
        </section>
      </main>
      <SiteFooter />
    </>
  );
}
