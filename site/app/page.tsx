import Link from "next/link";
import type { ReactNode } from "react";
import { AsOf } from "@/components/AsOf";
import { CommandBlock } from "@/components/CommandBlock";
import { type Figure, Figures } from "@/components/Figures";
import { LedgerTable } from "@/components/LedgerTable";
import { SiteFooter } from "@/components/SiteFooter";
import { SiteHeader } from "@/components/SiteHeader";
import { Stamp } from "@/components/Stamp";
import n from "@/components/Notice.module.css";
import { VpsDown } from "@/components/VpsDown";
import { dataUrl, vpsUrl } from "@/lib/config";
import { fixed4, shortKey } from "@/lib/format";
import { downloadRecipe, stem } from "@/lib/judge";
import { getGateway, getLeaderboard, getRecentStamps, getRoundIndex } from "@/lib/vps";
import { clusterText, gatewayWord, selfCheckFigure } from "@/lib/words";
import s from "./home.module.css";

export const revalidate = 60;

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
  const newest = index.ok ? index.data.entries.at(-1) : undefined;
  const hero = stamps.find((x) => x.basis === "verdict") ?? stamps[0];
  const heroEntry = hero && index.ok ? index.data.entries.find((e) => e.round === hero.round) : undefined;
  const count = (b: string) => stamps.filter((x) => x.basis === b).length;
  const matches = stamps.filter((x) => x.stamp.word === "MATCH").length;
  const mismatches = stamps.filter((x) => x.stamp.word === "MISMATCH").length;
  const unconfirmed = count("unconfirmed");
  const checkedAt = stamps.find((x) => x.fetchedAt !== null)?.fetchedAt ?? null;
  const base = vpsUrl();

  const figures: Figure[] = [];
  const sources: ReactNode[] = [];
  if (newest && index.ok) {
    figures.push({ label: "Latest published round", value: newest.round, note: `end block ${newest.endBlock}` });
    sources.push(<>Latest round: {index.url}, <AsOf at={index.fetchedAt} /></>);
  }
  if (board.ok) {
    const top = board.data.rows[0];
    figures.push({ label: "Miners scored", value: board.data.rows.length, note: `in round ${board.data.round}` });
    if (top) figures.push({ label: "Top skill", value: fixed4(top.skill), note: `uid ${top.uid}` });
    sources.push(<>Miners and skill: {board.url} (round {board.data.round}), <AsOf at={board.fetchedAt} /></>);
  }
  if (index.ok && stamps.length > 0) {
    figures.push({
      label: `Self-check, newest ${stamps.length} round${stamps.length === 1 ? "" : "s"}`,
      ...selfCheckFigure({ matches, mismatches, none: count("none"), unconfirmed }),
    });
    sources.push(
      checkedAt ? (
        <>Self-check: the check files under {base}/rounds/, <AsOf at={checkedAt} /></>
      ) : (
        <>Self-check: the check files under {base}/rounds/ could not be read.</>
      ),
    );
  }
  if (gateway.state === "open") {
    figures.push({ label: "Gateway", value: gatewayWord(gateway), note: `${gateway.health.budgetLeftToday} miner calls left today` });
    sources.push(<>Gateway: {gateway.url}/health, <AsOf at={gateway.fetchedAt} /></>);
  } else {
    figures.push({ label: "Gateway", value: gatewayWord(gateway) });
    if (gateway.state !== "not-open")
      sources.push(
        <>
          Gateway: {gateway.url}/health: {gateway.reason},{" "}
          <AsOf at={gateway.fetchedAt} verb={gateway.state === "unreachable" && gateway.stale ? "last read" : "checked"} />
        </>,
      );
  }
  const missing = [board, index].filter((x) => !x.ok);
  for (const x of missing) if (!x.ok) sources.push(<>Not shown: {x.url} could not be read ({x.reason}).</>);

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
              Ledgerline is a Bittensor subnet on testnet, netuid 697. Miners read invoices and
              receipts and return their fields as JSON. Each round a validator scores every answer
              against a known truth, publishes the full log, and checks the round by recomputing it
              from that log.
            </p>
          </div>
          <div className={s.proof}>
            {hero && heroEntry ? (
              <>
                <Stamp round={hero.round} word={hero.stamp.word} label={hero.basis === "unconfirmed" ? "NOT CONFIRMED" : undefined} sha={heroEntry.sha256} large href={`/rounds/${hero.round}`} />
                <p className={s.proofText}>
                  {hero.basis === "verdict"
                    ? `The validator re-ran ledgerline recompute on round ${hero.round}'s published log: ${hero.stamp.detail}.`
                    : hero.basis === "unconfirmed"
                      ? `Round ${hero.round} is the newest published round. Its self-check result could not be confirmed, so nothing is claimed about it. ${hero.stamp.detail}. The commands below check any round.`
                      : `Round ${hero.round} is the newest published round. ${hero.stamp.detail}. The commands below check any round.`}
                  {unconfirmed > (hero.basis === "unconfirmed" ? 1 : 0) &&
                    ` ${unconfirmed - (hero.basis === "unconfirmed" ? 1 : 0)} other recent round${unconfirmed - (hero.basis === "unconfirmed" ? 1 : 0) === 1 ? "" : "s"} could not be confirmed (see the figures below).`}{" "}
                  <Link href={`/rounds/${hero.round}`}>Round {hero.round} in full</Link>
                </p>
                <p className={s.proofText}>
                  {hero.fetchedAt ? (
                    hero.checked ? (
                      <>
                        Self-check from {base}/rounds/{stem(hero.round)}.check.json, <AsOf at={hero.fetchedAt} />
                      </>
                    ) : (
                      <>
                        No self-check file at {base}/rounds/{stem(hero.round)}.check.json, <AsOf at={hero.fetchedAt} />
                      </>
                    )
                  ) : (
                    <>
                      From {base}/rounds/{stem(hero.round)}.check.json: not read.
                    </>
                  )}
                </p>
              </>
            ) : index.ok ? (
              <NoRounds />
            ) : (
              <VpsDown url={index.url} reason={index.reason} />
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
            source={sources.map((x, k) => (
              <span className={s.src} key={k}>
                {x}
              </span>
            ))}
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
                name="Top five miners by skill"
                caption={`The 5 highest skills in published round ${board.data.round}.`}
                head={
                  <tr>
                    <th scope="col" className="n">UID</th>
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
              <p className="small muted">
                From {board.url}, <AsOf at={board.fetchedAt} />
              </p>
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
                text={downloadRecipe(newest.round, index.data.entries.map((e) => e.round), dataUrl())}
                copyLabel={`the commands for round ${newest.round}`}
              />
              <p className="small muted">
                The files come through this site&apos;s CDN; the validator serves the same files at{" "}
                <code>{vpsUrl()}</code>.
              </p>
            </>
          ) : index.ok ? (
            <NoRounds />
          ) : (
            <VpsDown url={index.url} reason={index.reason} />
          )}
        </section>
      </main>
      <SiteFooter />
    </>
  );
}
