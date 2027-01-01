import type { Metadata } from "next";
import Link from "next/link";
import { AsOf } from "@/components/AsOf";
import { LedgerTable } from "@/components/LedgerTable";
import { MatchStrip } from "@/components/MatchStrip";
import { RoundHead } from "@/components/rounds/RoundHead";
import { SiteFooter } from "@/components/SiteFooter";
import { SiteHeader } from "@/components/SiteHeader";
import { Stamp, StampWordTag } from "@/components/Stamp";
import { VpsDown } from "@/components/VpsDown";
import { dataUrl, vpsUrl } from "@/lib/config";
import { shortSha } from "@/lib/format";
import { logName } from "@/lib/judge";
import { getRecentStamps, getRoundIndex, RECENT } from "@/lib/vps";
import { matchCells, selfCheckTitle } from "@/lib/words";

export const revalidate = 60;
export const metadata: Metadata = { title: "Rounds" };

export default async function RoundsPage() {
  const index = await getRoundIndex();
  const stamps = index.ok ? await getRecentStamps(index.data) : [];
  const byRound = new Map(index.ok ? index.data.entries.map((e) => [e.round, e]) : []);
  const base = vpsUrl();
  const unconfirmed = stamps.filter((x) => x.basis === "unconfirmed").length;
  const checkedAt = stamps.find((x) => x.fetchedAt !== null)?.fetchedAt ?? null;
  const said = stamps.filter((x) => x.basis === "verdict");
  const top = said[0]; // the newest round with a verdict
  return (
    <>
      <SiteHeader current="rounds" />
      <main id="main">
        <RoundHead
          title="Rounds"
          stamp={top && <Stamp round={top.round} word={top.stamp.word} sha={byRound.get(top.round)!.sha256} href={`/rounds/${top.round}`} large />}
        >
          <p>
            The newest {RECENT} published rounds. Each round&rsquo;s log is published two tempos after it
            ends, and the validator&rsquo;s self-check recomputes it from that log.
          </p>
        </RoundHead>
        <div className="wrap">
          {stamps.length > 0 && (
            <section className="section" aria-labelledby="strip">
              <h2 id="strip">{selfCheckTitle(said.length, stamps.length)}</h2>
              <MatchStrip cells={matchCells(stamps)} />
            </section>
          )}
          {index.ok ? (
            <section className="section" aria-label="Published rounds">
              <LedgerTable
                name="Newest published rounds"
                caption="Open a round for its scores, its hashes, its self-check and the command that recomputes it."
                head={
                  <tr>
                    <th scope="col" className="n">Round</th>
                    <th scope="col" className="n">End block</th>
                    <th scope="col">Log sha256 (uncompressed)</th>
                    <th scope="col">Self-check</th>
                    <th scope="col">Raw log</th>
                  </tr>
                }
              >
                {stamps.map(({ round, stamp, basis }) => {
                  const e = byRound.get(round);
                  return (
                    <tr key={round}>
                      <td className="n">
                        <Link href={`/rounds/${round}`}>{round}</Link>
                      </td>
                      <td className="n">{e?.endBlock}</td>
                      <td>
                        <code title={e?.sha256}>{e ? shortSha(e.sha256) : ""}</code>
                      </td>
                      <td>
                        <StampWordTag word={stamp.word} label={basis === "unconfirmed" ? "NOT CONFIRMED" : undefined} />
                      </td>
                      <td>
                        <a href={`${dataUrl()}/rounds/${logName(round)}`}>{logName(round)}</a>
                      </td>
                    </tr>
                  );
                })}
              </LedgerTable>
              <p className="muted small">
                MATCH or MISMATCH is the self-check&rsquo;s own result for the log&rsquo;s current bytes. NOT
                CHECKED means there is no such result yet: the self-check has not run, has not reached a
                verdict, or ran on other bytes. NOT CONFIRMED means this site could not confirm it: the check
                or the log could not be read, or the log does not match its index entry, so nothing is
                claimed either way.
                {unconfirmed > 0 && ` ${unconfirmed} of these rounds could not be confirmed.`}
              </p>
              <p className="muted small">
                <span className="line">
                  From {index.url}, <AsOf at={index.fetchedAt} />
                </span>
                <span className="line">
                  Self-check results from the check files under {base}/rounds/,{" "}
                  {checkedAt ? <AsOf at={checkedAt} /> : "which could not be read."}
                </span>
              </p>
            </section>
          ) : (
            <VpsDown url={index.url} reason={index.reason} />
          )}
        </div>
      </main>
      <SiteFooter />
    </>
  );
}
