import Link from "next/link";
import { AsOf } from "@/components/AsOf";
import { CommandBlock } from "@/components/CommandBlock";
import { type Figure, Figures } from "@/components/Figures";
import { LedgerTable } from "@/components/LedgerTable";
import { SiteFooter } from "@/components/SiteFooter";
import { SiteHeader } from "@/components/SiteHeader";
import { Stamp } from "@/components/Stamp";
import { VpsDown } from "@/components/VpsDown";
import { vpsUrl } from "@/lib/config";
import { fixed4, shortKey } from "@/lib/format";
import { downloadRecipe } from "@/lib/judge";
import { getGateway, getLeaderboard, getRecentStamps, getRoundIndex } from "@/lib/vps";
import { clusterText } from "@/lib/words";
import s from "./home.module.css";

export const revalidate = 60;

export default async function Home() {
  const [board, index, gateway] = await Promise.all([getLeaderboard(), getRoundIndex(), getGateway()]);
  const stamps = index.ok ? await getRecentStamps(index.data) : [];
  const newest = index.ok ? index.data.entries.at(-1) : undefined;
  const hero = stamps.find((x) => x.stamp.word !== "NOT CHECKED") ?? stamps[0];
  const heroEntry = hero && index.ok ? index.data.entries.find((e) => e.round === hero.round) : undefined;
  const count = (w: string) => stamps.filter((x) => x.stamp.word === w).length;

  const figures: Figure[] = [];
  if (newest) figures.push({ label: "Latest published round", value: newest.round, note: `end block ${newest.endBlock}` });
  if (board.ok) {
    const top = board.data.rows[0];
    figures.push({ label: "Miners scored", value: board.data.rows.length, note: `in round ${board.data.round}` });
    if (top) figures.push({ label: "Top skill", value: fixed4(top.skill), note: `uid ${top.uid}` });
  }
  if (index.ok)
    figures.push({
      label: `Self-check, newest ${stamps.length} round${stamps.length === 1 ? "" : "s"}`,
      value: `${count("MATCH")} MATCH`,
      note: `${count("MISMATCH")} MISMATCH, ${count("NOT CHECKED")} not checked`,
    });
  figures.push(
    gateway.state === "open"
      ? { label: "Gateway", value: "Open", note: `${gateway.health.budgetLeftToday} miner calls left today` }
      : { label: "Gateway", value: gateway.state === "not-open" ? "Not open yet" : "Unreachable" },
  );

  return (
    <>
      <SiteHeader current="home" />
      <main id="main" className="wrap">
        <section className={s.hero} aria-labelledby="tagline">
          <div className={s.copy}>
            <h1 id="tagline" className={s.tagline}>
              Every extraction has a receipt.
            </h1>
            <p className="lead">
              Ledgerline is a Bittensor subnet on testnet, netuid 697. Miners turn photos of invoices
              and receipts into JSON. A validator scores every answer against a known truth, publishes
              the full log, and checks each round by recomputing it from that log.
            </p>
          </div>
          <div className={s.proof}>
            {hero && heroEntry ? (
              <>
                <Stamp round={hero.round} word={hero.stamp.word} sha={heroEntry.sha256} large />
                <p className={s.proofText}>
                  {hero.stamp.word === "NOT CHECKED"
                    ? `Round ${hero.round} is the newest published round. No round has a self-check result yet (${hero.stamp.detail}); the command below checks any round.`
                    : `The validator re-ran ledgerline recompute on round ${hero.round}'s published log: ${hero.stamp.detail}.`}{" "}
                  <Link href={`/rounds/${hero.round}`}>Round {hero.round} in full</Link>
                </p>
                {index.ok && (
                  <p className={s.proofText}>
                    From rounds/index.json, <AsOf at={index.fetchedAt} />.
                  </p>
                )}
              </>
            ) : (
              <VpsDown url={index.url} reason={index.ok ? "no published rounds yet" : index.reason} />
            )}
          </div>
          <div className={s.actions}>
            <Link className={s.primary} href="/try">
              Try an extraction
            </Link>
            <Link className={s.secondary} href="/verify">
              Verify a round
            </Link>
          </div>
        </section>

        <section className="section" aria-labelledby="live">
          <h2 id="live" className="visually-hidden">
            Live figures
          </h2>
          <Figures
            items={figures}
            source={
              board.ok && index.ok ? (
                <>
                  From leaderboard.json (round {board.data.round}), rounds/index.json and the newest{" "}
                  {stamps.length} check files at {vpsUrl()}; <AsOf at={board.fetchedAt} />.
                </>
              ) : (
                `Not shown: ${[board, index].filter((x) => !x.ok).map((x) => x.url).join(" and ")} could not be read.`
              )
            }
          />
        </section>

        <section className="section" aria-labelledby="how">
          <h2 id="how">How a round works</h2>
          <ol className={s.steps}>
            <li>
              <h3>The validator makes the test</h3>
              <p className="muted">
                Each round it generates 8 invoices and receipts from a seed nobody can choose: a hash
                chain committed on chain, mixed with a public drand pulse. It knows the right value
                of every field.
              </p>
            </li>
            <li>
              <h3>Miners extract</h3>
              <p className="muted">
                Every miner gets the same 8 images and returns JSON for each, signed with its hotkey.
                Amounts must match exactly; text is scored by character error rate.
              </p>
            </li>
            <li>
              <h3>Scores, weights, then the log</h3>
              <p className="muted">
                The validator scores every field, sets weights on chain through commit-reveal, and
                publishes the round&apos;s full log two tempos later, so anyone can recompute it.
              </p>
            </li>
          </ol>
        </section>

        <section className="section" aria-labelledby="defenses">
          <h2 id="defenses">What stops gaming</h2>
          <ul className={s.defenses}>
            <li>
              <h3>Scores stay hidden until weights are revealed</h3>
              <p className="muted">
                Weights go on chain through commit-reveal (2 tempos of 360 blocks), and each log is
                published only after that, so no one can copy the scores in time.
              </p>
            </li>
            <li>
              <h3>Copies are paid as one miner</h3>
              <p className="muted">
                Hotkeys that share a coldkey, return identical answers, or share too many rare mistakes
                form one cluster, and its members split one miner&apos;s weight. Live since round 46
                (formula v4-syn-llr); see the cluster column on the <Link href="/leaderboard">leaderboard</Link>.
              </p>
            </li>
            <li>
              <h3>New documents with known answers</h3>
              <p className="muted">
                Every round&apos;s documents are generated fresh, so there is nothing to memorise, and
                the validator knows every right value. Their seed is fixed in advance by the committed
                hash chain and the drand pulse, so nobody picks them, and recompute checks it.
              </p>
            </li>
          </ul>
          <p className={s.limit}>
            What this does not stop: one person running several genuinely different extraction
            pipelines. No rule based on answers can; the aim is that this costs as much as running
            honest miners.
          </p>
        </section>

        <section className="section" aria-labelledby="top">
          <h2 id="top">Top of the leaderboard</h2>
          {board.ok ? (
            <>
              <LedgerTable
                caption={`The 5 highest skills in published round ${board.data.round}.`}
                head={
                  <tr>
                    <th scope="col">UID</th>
                    <th scope="col">Hotkey</th>
                    <th scope="col">Cluster</th>
                    <th scope="col" className="n">Skill</th>
                    <th scope="col" className="n">Weight (u16)</th>
                  </tr>
                }
              >
                {board.data.rows.slice(0, 5).map((r) => (
                  <tr key={r.hotkey}>
                    <td className="n">{r.uid}</td>
                    <td>
                      <code title={r.hotkey}>{shortKey(r.hotkey)}</code>
                    </td>
                    <td>{clusterText(r)}</td>
                    <td className="n">{fixed4(r.skill)}</td>
                    <td className="n">{r.weightU16 ?? "not set"}</td>
                  </tr>
                ))}
              </LedgerTable>
              <p>
                <Link href="/leaderboard">All {board.data.rows.length} miners</Link>
              </p>
            </>
          ) : (
            <VpsDown url={board.url} reason={board.reason} />
          )}
        </section>

        <section className="section" aria-labelledby="check">
          <h2 id="check">Check a round yourself</h2>
          {newest && index.ok ? (
            <>
              <p className="muted">
                These commands download round {newest.round}&apos;s log, the earlier rounds recompute
                reads and the index, then replay the round against the chain. MATCH means every
                score and weight came out the same. <Link href="/verify">What each step does</Link>
              </p>
              <CommandBlock
                caption={`Round ${newest.round}: download and recompute (Linux or macOS, in a checkout of the Ledgerline repository after uv sync --extra chain)`}
                text={downloadRecipe(newest.round, index.data.entries.map((e) => e.round), vpsUrl())}
                copyLabel={`the commands for round ${newest.round}`}
              />
            </>
          ) : (
            <VpsDown url={index.url} reason={index.ok ? "no published rounds yet" : index.reason} />
          )}
        </section>
      </main>
      <SiteFooter />
    </>
  );
}
