import type { Metadata } from "next";
import { AsOf } from "@/components/AsOf";
import { Hotkey } from "@/components/Hotkey";
import { LedgerTable } from "@/components/LedgerTable";
import { PageHead } from "@/components/PageHead";
import { SiteFooter } from "@/components/SiteFooter";
import { SiteHeader } from "@/components/SiteHeader";
import { VpsDown } from "@/components/VpsDown";
import { fixed4 } from "@/lib/format";
import { getLeaderboard } from "@/lib/vps";
import { clusterText, reasonsText, weightsLine } from "@/lib/words";

export const revalidate = 60;
export const metadata: Metadata = { title: "Leaderboard" };

export default async function LeaderboardPage() {
  const board = await getLeaderboard();
  return (
    <>
      <SiteHeader current="leaderboard" />
      <main id="main" className="wrap">
        <PageHead title="Leaderboard">
          Every miner the validator scored in the latest published round, highest skill first. Skill
          compares a miner&apos;s accuracy with the validator&apos;s own OCR baseline: 0 is no better
          than the baseline, 1 is every field right with answers inside 8 seconds.
        </PageHead>
        {board.ok ? (
          <section className="section" aria-label="Miners">
            <p>{weightsLine(board.data.round, board.data.weightsStatus, board.data.rows.some((r) => r.weightU16 !== null))}</p>
            <p className="muted small">
              A cluster is a set of hotkeys linked by a shared coldkey or by their answers; it is paid as
              one miner and its members split that weight equally. Weights are on chain only after
              commit-reveal, so this page is two tempos behind the chain on purpose.
            </p>
            <LedgerTable
              name="Miners in the latest published round"
              caption={
                <>
                  Published round {board.data.round}
                  {board.data.dropped > 0 && ` (${board.data.dropped} malformed rows not shown)`}, from {board.url},{" "}
                  <AsOf at={board.fetchedAt} />
                </>
              }
              head={
                <tr>
                  <th scope="col" className="n">UID</th>
                  <th scope="col">Hotkey</th>
                  <th scope="col">Cluster</th>
                  <th scope="col" className="n">Skill</th>
                  <th scope="col" className="n">EMA, generated docs</th>
                  <th scope="col" className="n">Rounds</th>
                  <th scope="col" className="n">Median latency (s)</th>
                  <th scope="col" className="n">Submitted weight (u16)</th>
                  <th scope="col" className="n">Valid docs</th>
                  <th scope="col" className="text">Reasons</th>
                </tr>
              }
            >
              {board.data.rows.map((r) => (
                <tr key={r.hotkey}>
                  <td className="n">{r.uid}</td>
                  <td>
                    <Hotkey value={r.hotkey} what={`hotkey of uid ${r.uid}`} />
                  </td>
                  <td>{clusterText(r)}</td>
                  <td className="n">{fixed4(r.skill)}</td>
                  <td className="n">{fixed4(r.emaSyn)}</td>
                  <td className="n">{r.rounds}</td>
                  <td className="n">{r.medianLatencyS === null ? "none" : r.medianLatencyS.toFixed(1)}</td>
                  <td className="n">{r.weightU16 ?? "not set"}</td>
                  <td className="n">
                    {r.validDocs}/{r.docs}
                  </td>
                  <td className="text">{reasonsText(r) || "none"}</td>
                </tr>
              ))}
            </LedgerTable>
          </section>
        ) : (
          <VpsDown url={board.url} reason={board.reason} />
        )}
      </main>
      <SiteFooter />
    </>
  );
}
