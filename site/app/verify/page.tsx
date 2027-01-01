import type { Metadata } from "next";
import Link from "next/link";
import { AsOf } from "@/components/AsOf";
import { CommandBlock } from "@/components/CommandBlock";
import { CommandTabs } from "@/components/CommandTabs";
import { PageHead } from "@/components/PageHead";
import { SectionHead } from "@/components/SectionHead";
import { SiteFooter } from "@/components/SiteFooter";
import { SiteHeader } from "@/components/SiteHeader";
import { StampWordTag } from "@/components/Stamp";
import { VpsDown } from "@/components/VpsDown";
import { dataUrl, REPO_URL, vpsUrl } from "@/lib/config";
import { downloadRecipe, verifyCommand, windowFrom } from "@/lib/judge";
import { BACKLOG } from "@/lib/verdict";
import { gapNote, ownRunCaption, quickTranscript, transcript, transcriptText } from "@/lib/transcript";
import { getRoundIndex } from "@/lib/vps";
import s from "./verify.module.css";

export const revalidate = 60;
export const metadata: Metadata = { title: "Verify a round" };

const UV_INSTALL = "https://docs.astral.sh/uv/getting-started/installation/";

export default async function VerifyPage() {
  const index = await getRoundIndex();
  const newest = index.ok ? index.data.entries.at(-1) : undefined;
  // F12: both tabs show the command for the round their recorded runs are of, so each command
  // and its output match exactly; the latest round is named under the tabs.
  const specimen = quickTranscript.round;
  return (
    <>
      <SiteHeader current="verify" />
      <main id="main" className="wrap">
        <PageHead title="Verify a round">
          Every score on this site can be recomputed from the published logs. One command downloads a
          round, checks every file against its sha256, and recomputes it on your machine.
        </PageHead>

        <section className="section" aria-labelledby="command">
          <SectionHead id="command" title="Command" />
          {/* F4, F12: each tab holds its command and the recorded run of exactly that command; F27:
              the names say what each check is and where it runs. CSS only, so they switch with
              scripts off. */}
          <CommandTabs
            name="verify-command"
            label="Which check to show"
            tabs={[
              {
                id: "plain",
                label: "Quick check (any OS)",
                panel: (
                  <div className={s.pair}>
                    <CommandBlock
                      caption={`Round ${quickTranscript.round}, the specimen round. Runs on any OS; the chain checks print skip.`}
                      text={verifyCommand(quickTranscript.round)}
                      copyLabel={`the quick verify command for round ${quickTranscript.round}`}
                    />
                    <CommandBlock
                      caption={ownRunCaption(quickTranscript)}
                      text={transcriptText(quickTranscript)}
                      copyLabel={`the output of the quick check of round ${quickTranscript.round}`}
                      kind="output"
                    />
                  </div>
                ),
              },
              {
                id: "chain",
                label: "Full chain check (Linux/macOS)",
                panel: (
                  <div className={s.pair}>
                    <CommandBlock
                      caption={`Round ${transcript.round}, also checking the validator's identity, the seed's hash-chain commitment and the drand pulse the chain stores (testnet, netuid 697).`}
                      text={`${verifyCommand(transcript.round)} --chain`}
                      copyLabel={`the full chain verify command for round ${transcript.round}`}
                    />
                    <CommandBlock
                      caption={ownRunCaption(transcript)}
                      text={transcriptText(transcript)}
                      copyLabel={`the output of the full chain check of round ${transcript.round}`}
                      kind="output"
                    />
                  </div>
                ),
              },
            ]}
          />
          {newest && newest.round !== specimen && (
            <CommandBlock
              caption={`The newest public round, ${newest.round}. Add --chain on Linux or macOS.`}
              text={verifyCommand(newest.round)}
              copyLabel={`the command that verifies round ${newest.round}`}
            />
          )}
          <p className="small muted measure">
            {transcript.exit === quickTranscript.exit ? `Both are real runs, exit code ${transcript.exit}.` : "Both are real runs."}{" "}
            {gapNote("the quick run")} On Windows a note comes first and the signatures line is a skip.
          </p>
          {index.ok ? (
            <p className="small muted measure">
              The files come through this site&apos;s CDN; the validator serves the same files at{" "}
              <code>{vpsUrl()}</code>. For another round, open it from <Link href="/rounds">Rounds</Link>.
              Index <AsOf at={index.fetchedAt} />
            </p>
          ) : (
            <VpsDown url={index.url} reason={index.reason} />
          )}
          <p className="small muted measure">
            GitHub&apos;s machines recompute the newest published round several times a day from the public files, and check its
            seed commitment and drand pulse against testnet, with no access to our server:{" "}
            <a href={`${REPO_URL}/actions/workflows/verify-live.yml`}>see the runs</a>.
          </p>
          <p className="small muted measure">
            The code is at <a href={REPO_URL}>{REPO_URL.replace("https://", "")}</a>.
          </p>
        </section>

        <section className="section" aria-labelledby="requirements">
          <SectionHead id="requirements" title="Requirements" />
          <p className="measure">
            Needs git and <a href={UV_INSTALL}>uv</a>; <code className={s.flag}>--python 3.12</code> fetches Python 3.12 if needed.
          </p>
          <details className={s.manual}>
            <summary>Linux, macOS and Windows</summary>
            <ul className={s.list}>
              <li className="measure">
                <strong>Linux or macOS</strong> for the signature checks and{" "}
                <code className={s.flag}>--chain</code>: the <code>chain</code> extra installs bittensor there.
              </li>
              <li className="measure">
                <strong>On Windows</strong> the extra installs nothing, so verify sets{" "}
                <code className={s.flag}>--skip-signatures</code> itself and prints a note saying the
                signatures were taken from the log.
              </li>
            </ul>
          </details>
        </section>

        <section className="section" aria-labelledby="steps">
          <SectionHead id="steps" title="What the command does" />
          <ol className={s.steps}>
            <li>
              <h3>Download</h3>
              <p className="muted measure">
                The round&apos;s log and the published rounds before it, back to the 50-round window
                recompute reads for the moving averages and the clusters; round i + 1 once it is
                published; and <code>rounds/index.json</code>, from this site&apos;s public files.
                {index.ok && ` For round ${specimen} that is rounds ${windowFrom(specimen)} to ${specimen + 1}, those in the index.`}
              </p>
            </li>
            <li>
              <h3>Check sha256</h3>
              <p className="muted measure">
                Each file&apos;s hash must equal the one in <code>rounds/index.json</code>. A mismatch
                or a missing file stops the run with exit code 2, so partial data never reaches a verdict.
              </p>
            </li>
            <li>
              <h3>Recompute</h3>
              <p className="muted measure">
                <code>ledgerline recompute</code> regenerates the round&apos;s documents from its seed,
                checks every miner&apos;s signature (Linux/macOS), rescores every answer and replays the
                clusters and weights. With <code className={s.flag}>--chain</code> it also checks the
                validator&apos;s identity, the seed&apos;s hash-chain commitment and the drand pulse the chain stores.
              </p>
            </li>
            <li>
              <h3>Compare</h3>
              <p className="muted measure">
                Each check prints one line: <code>ok</code>, <code>FAIL</code>, or <code>skip</code> with
                the reason it could not run. The last line is the verdict, and the exit code says the
                same: 0 MATCH, 1 MISMATCH, 2 an input or setup error, 3 inconclusive.
              </p>
            </li>
          </ol>
        </section>

        <section className="section" aria-labelledby="words">
          <SectionHead id="words" title="What a stamp means" />
          <dl className={s.words}>
            <dt>
              <StampWordTag word="MATCH" />
            </dt>
            <dd className="measure">
              The validator&apos;s self-check ran recompute on this exact log and every check that ran
              passed. Skipped checks are listed on the round&apos;s page and never count as passed.
            </dd>
            <dt>
              <StampWordTag word="MISMATCH" />
            </dt>
            <dd className="measure">The self-check ran on this exact log and at least one check failed; the round page names it.</dd>
            <dt>
              <StampWordTag word="NOT CHECKED" />
            </dt>
            <dd className="measure">
              No result for the log&apos;s current bytes: the self-check has not run yet, it has not
              reached a verdict (it tries up to 4 times, 15 minutes apart), or the log changed after it
              ran. The self-check covers only the newest {BACKLOG} published rounds, so an older round
              without a result will not get one. The site never fills this in itself.
            </dd>
            <dt>
              <StampWordTag word="NOT CHECKED" label="NOT CONFIRMED" />
            </dt>
            <dd className="measure">
              This site could not confirm which of the above applies: it could not read the check file
              or the log, or the log does not match its entry in the index. It claims nothing either way.
            </dd>
          </dl>
        </section>

        <section className="section" aria-labelledby="late">
          <SectionHead id="late" title="Why logs are two tempos late" />
          <p className="muted measure">
            Weights are set with commit-reveal: the chain keeps a validator&apos;s weights hidden for two
            tempos (commit_reveal_period 2, a tempo is 360 blocks). A log holds every score, so
            publishing it sooner would reveal the weights before the chain does. Each log is published
            once 2 tempos (720 blocks) have passed since its round ended.
          </p>
        </section>

        <section className="section" aria-labelledby="download">
          <SectionHead id="download" title="Download the files yourself" />
          <details className={s.manual}>
            <summary>Show the shell commands</summary>
            <p className="small muted measure">
              The same download, step by step, then recompute from a checkout of the repository
              (<code>uv sync --extra chain</code> first).
            </p>
            {newest && index.ok ? (
              <CommandBlock
                caption={`Round ${newest.round}, from rounds/index.json fetched with this page`}
                text={downloadRecipe(newest.round, index.data.entries.map((e) => e.round), dataUrl())}
                copyLabel={`the download commands for round ${newest.round}`}
              />
            ) : (
              <p className="small muted measure">These commands appear once the round index is reachable and lists a round.</p>
            )}
          </details>
        </section>
      </main>
      <SiteFooter />
    </>
  );
}
