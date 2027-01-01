import type { Metadata } from "next";
import Link from "next/link";
import { AsOf } from "@/components/AsOf";
import { CommandBlock } from "@/components/CommandBlock";
import { CommandTabs } from "@/components/CommandTabs";
import { PageHead } from "@/components/PageHead";
import { SectionHead } from "@/components/SectionHead";
import { SiteFooter } from "@/components/SiteFooter";
import { SiteHeader } from "@/components/SiteHeader";
import { VpsDown } from "@/components/VpsDown";
import { RunCard, type RunView } from "@/components/home/RunCard";
import { dataUrl, REPO_URL, vpsUrl } from "@/lib/config";
import { downloadRecipe, type TranscriptView, verifyCommand, windowFrom } from "@/lib/judge";
import { chainRun, countLine, excerpt, quickRun, type Run } from "@/lib/runcard";
import { gapNote, ownRunCaption, quickTranscript, transcript, transcriptText } from "@/lib/transcript";
import { BACKLOG } from "@/lib/verdict";
import { getRoundIndex } from "@/lib/vps";
import s from "./verify.module.css";

export const revalidate = 60;
export const metadata: Metadata = { title: "Verify a round" };

const UV_INSTALL = "https://docs.astral.sh/uv/getting-started/installation/";

const runFile = (name: string) => `${REPO_URL}/blob/main/site/content/${name}`;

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

/** One check: its command for the newest round, its command for the recorded round, and the run card
 * of exactly that second command (F4, F12). The card is an excerpt; the same output as text is
 * folded under it. */
function CheckPanel({ newest, chain, run, of, file, about, gaps }: {
  newest: number | undefined;
  chain: boolean;
  run: Run;
  of: TranscriptView;
  file: string;
  about: string;
  gaps: string;
}) {
  const kind = chain ? "full chain" : "quick";
  const command = (round: number) => verifyCommand(round) + (chain ? " --chain" : "");
  return (
    <div className={s.pair}>
      <div className={s.commands}>
        {newest !== undefined && newest !== of.round && (
          <CommandBlock caption={`The newest public round, ${newest}.`} text={command(newest)} copyLabel={`the ${kind} command that verifies round ${newest}`} />
        )}
        <CommandBlock caption={`Round ${of.round}, the run shown here. ${about}`} text={command(of.round)} copyLabel={`the ${kind} verify command for round ${of.round}`} />
      </div>
      <div className={s.card}>
        <RunCard run={view(run)} where={of.platform ? `on ${of.platform}` : "recorded"} href={runFile(file)} />
        <details className={s.fold}>
          <summary>The output as text</summary>
          <CommandBlock caption={ownRunCaption(of)} text={transcriptText(of)} copyLabel={`the output of the ${kind} check of round ${of.round}`} kind="output" />
          <p className="small muted measure">{gaps}</p>
        </details>
      </div>
    </div>
  );
}

export default async function VerifyPage() {
  const index = await getRoundIndex();
  const newest = index.ok ? index.data.entries.at(-1) : undefined;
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
          {/* F27: the names say what each check is and where it runs. CSS only, so they switch with
              scripts off. */}
          <CommandTabs
            name="verify-command"
            label="Which check to show"
            tabs={[
              {
                id: "plain",
                label: "Quick check (any OS)",
                panel: (
                  <CheckPanel
                    newest={newest?.round}
                    chain={false}
                    run={quickRun}
                    of={quickTranscript}
                    file="verify-transcript-nochain.json"
                    about="Runs on any OS; the chain checks print skip."
                    gaps={`${gapNote("the quick run")} On Windows a note comes first and the signatures line is a skip.`}
                  />
                ),
              },
              {
                id: "chain",
                label: "Full chain check (Linux/macOS)",
                panel: (
                  <CheckPanel
                    newest={newest?.round}
                    chain
                    run={chainRun}
                    of={transcript}
                    file="verify-transcript.json"
                    about="It also checks the validator’s identity, the seed’s hash-chain commitment and the drand pulse the chain stores (testnet, netuid 697)."
                    gaps={gapNote("the quick run")}
                  />
                ),
              },
            ]}
          />
          {!index.ok && <VpsDown url={index.url} reason={index.reason} />}

          <div className={s.notes}>
            <div>
              <h3 id="requirements">Requirements</h3>
              <p>
                Needs git and <a href={UV_INSTALL}>uv</a>; <code className={s.flag}>--python 3.12</code> fetches Python 3.12 if needed.
              </p>
              <details className={s.fold}>
                <summary>Linux, macOS and Windows</summary>
                <ul className={s.list}>
                  <li>
                    <strong>Linux or macOS</strong> for the signature checks and{" "}
                    <code className={s.flag}>--chain</code>: the <code>chain</code> extra installs bittensor there.
                  </li>
                  <li>
                    <strong>On Windows</strong> the extra installs nothing, so verify sets{" "}
                    <code className={s.flag}>--skip-signatures</code> itself and prints a note saying the
                    signatures were taken from the log.
                  </li>
                </ul>
              </details>
            </div>
            <div>
              <h3>The code and the files</h3>
              <p>
                The code is at <a href={REPO_URL}>{REPO_URL.replace("https://", "")}</a>.
                {index.ok && (
                  <>
                    {" "}
                    The files come through this site&rsquo;s CDN; the validator serves the same files at <code>{vpsUrl()}</code>. For
                    another round, open it from <Link href="/rounds">Rounds</Link>. Index <AsOf at={index.fetchedAt} />
                  </>
                )}
              </p>
            </div>
            <div>
              <h3>GitHub runs it too</h3>
              <p>
                GitHub&rsquo;s machines recompute the newest published round about twice a day from the public files, and check its
                seed commitment and drand pulse against testnet, with no access to our server:{" "}
                <a href={`${REPO_URL}/actions/workflows/verify-live.yml`}>see the runs</a>.
              </p>
            </div>
          </div>

          <div>
            <h3 id="download" className={s.download}>Download the files yourself</h3>
            <details className={s.fold}>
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
          </div>
        </section>

        <section className="section" aria-labelledby="steps">
          <SectionHead id="steps" title="What the command does" />
          <ol className={s.steps}>
            <li>
              <h3>Download</h3>
              <p className="muted">
                The round&rsquo;s log and the published rounds before it, back to the 50-round window
                recompute reads for the moving averages and the clusters; round i + 1 once it is
                published; and <code>rounds/index.json</code>, from this site&rsquo;s public files.
                {index.ok && ` For round ${specimen} that is rounds ${windowFrom(specimen)} to ${specimen + 1}, those in the index.`}
              </p>
            </li>
            <li>
              <h3>Check sha256</h3>
              <p className="muted">
                Each file&rsquo;s hash must equal the one in <code>rounds/index.json</code>. A mismatch
                or a missing file stops the run with exit code 2, so partial data never reaches a verdict.
              </p>
            </li>
            <li>
              <h3>Recompute</h3>
              <p className="muted">
                <code>ledgerline recompute</code> regenerates the round&rsquo;s documents from its seed,
                checks every miner&rsquo;s signature (Linux/macOS), rescores every answer and replays the
                clusters and weights. With <code className={s.flag}>--chain</code> it also checks the
                validator&rsquo;s identity, the seed&rsquo;s hash-chain commitment and the drand pulse the chain stores.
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
          <SectionHead id="words" title="What a stamp means" />
          <dl className={s.words}>
            <div>
              <dt>
                <span className={s.stamp}>MATCH</span>
              </dt>
              <dd>
                The validator&rsquo;s self-check ran recompute on this exact log and every check that ran
                passed. Skipped checks are listed on the round&rsquo;s page and never count as passed.
              </dd>
            </div>
            <div>
              <dt>
                <span className={s.stamp} data-word="MISMATCH">MISMATCH</span>
              </dt>
              <dd>The self-check ran on this exact log and at least one check failed; the round page names it.</dd>
            </div>
            <div>
              <dt>
                <span className={s.stamp} data-word="NOT CHECKED">NOT CHECKED</span>
              </dt>
              <dd>
                No result for the log&rsquo;s current bytes: the self-check has not run yet, it has not
                reached a verdict (it tries up to 4 times, 15 minutes apart), or the log changed after it
                ran. The self-check covers only the newest {BACKLOG} published rounds, so an older round
                without a result will not get one. The site never fills this in itself.
              </dd>
            </div>
            <div>
              <dt>
                <span className={s.stamp} data-word="NOT CONFIRMED">NOT CONFIRMED</span>
              </dt>
              <dd>
                This site could not confirm which of the above applies: it could not read the check file
                or the log, or the log does not match its entry in the index. It claims nothing either way.
              </dd>
            </div>
          </dl>
        </section>

        <section className={`section ${s.split}`} aria-labelledby="late">
          <SectionHead id="late" title="Why logs are two tempos late" />
          <p className="muted measure">
            Weights are set with commit-reveal: the chain keeps a validator&rsquo;s weights hidden for two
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
