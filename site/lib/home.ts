/** The home page's live parts, built from what the VPS reads returned. Pure, so the VPS-down and
 * partial states are tested without a server: a failed read is listed in `missing`, never shown
 * as a figure. The committed specimen and share story do not pass through here; they render
 * whatever the VPS does. */

import type { Source } from "@/components/Provenance";
import type { ReceiptVerdict } from "@/components/Receipt";
import { fixed4 } from "./format";
import type { Leaderboard, LeaderboardRow, RoundIndex } from "./parse";
import type { StampWord } from "./verdict";
import type { GatewayState, Live, RoundStamp } from "./vps";
import { gatewayWord, isWholeFleet, type MatchCell, matchCells } from "./words";

export interface HomeFigure {
  label: string;
  value: string;
  note?: string;
}

export interface HomeLive {
  /** The status chip: the newest round with a verdict, else the newest round as "not checked". */
  chip: { round: number; word: StampWord | null; fetchedAt: string | null; newest: boolean } | null;
  newestRound: number | null;
  /** Rounds whose check carries a verdict for the log's current bytes. */
  verdicts: number;
  cells: MatchCell[];
  figures: HomeFigure[];
  sources: Source[];
  missing: { label: string; url: string; reason: string }[];
  /** The newest fetch time among the sources: the provenance line's time. */
  fetchedAt: string | null;
}

/** Who the top cluster is, without naming a copy as the top miner: rows[0] is often an exact copy
 * (a cluster's members share its skill), so the note names the member whose committed role is an
 * honest miner and counts the hotkeys linked to it. With no honest member it only counts. */
export function topClusterNote(rows: readonly LeaderboardRow[], roles: Readonly<Record<string, string>>): string | null {
  const top = rows[0];
  if (!top) return null;
  const members = top.cluster === null ? [top] : rows.filter((r) => r.cluster === top.cluster);
  const honest = members.find((r) => roles[r.hotkey]?.startsWith("honest"));
  if (honest) {
    const others = members.length - 1;
    const linked = others > 0 ? ` + ${others} linked hotkey${others === 1 ? "" : "s"}` : "";
    return `uid ${honest.uid} ${roles[honest.hotkey]}${linked}`;
  }
  if (top.cluster === null) return "1 hotkey, not in a cluster";
  return `${members.length} hotkey${members.length === 1 ? "" : "s"} in one cluster`;
}

export function homeLive({
  base,
  roles,
  board,
  index,
  gateway,
  stamps,
}: {
  base: string;
  /** The committed hotkey -> role map (content/roles.json). */
  roles: Readonly<Record<string, string>>;
  board: Live<Leaderboard>;
  index: Live<RoundIndex>;
  gateway: GatewayState;
  stamps: RoundStamp[];
}): HomeLive {
  const figures: HomeFigure[] = [];
  const sources: Source[] = [];
  const missing: HomeLive["missing"] = [];
  const newest = index.ok ? index.data.entries.at(-1) : undefined;

  if (index.ok) {
    if (newest) figures.push({ label: "Latest round", value: String(newest.round), note: `published · end block ${newest.endBlock}` });
    sources.push({ label: "Latest round", url: index.url, fetchedAt: index.fetchedAt });
  } else missing.push({ label: "Latest round", url: index.url, reason: index.reason });

  if (board.ok) {
    const top = board.data.rows[0];
    // F21: "all our demo fleet" only when the round's hotkeys are exactly the committed fleet.
    const fleet = isWholeFleet(roles, board.data.rows.map((r) => r.hotkey)) ? " · all our demo fleet" : "";
    figures.push({ label: "Miners scored", value: String(board.data.rows.length), note: `in round ${board.data.round}${fleet}` });
    const note = topClusterNote(board.data.rows, roles);
    if (top && note) figures.push({ label: "Top cluster skill", value: fixed4(top.skill), note });
    sources.push({ label: "Miners and skill", url: board.url, fetchedAt: board.fetchedAt });
  } else missing.push({ label: "Miners and skill", url: board.url, reason: board.reason });

  if (index.ok && stamps.length > 0) {
    const checkedAt = stamps.find((x) => x.fetchedAt !== null)?.fetchedAt ?? null;
    if (checkedAt) sources.push({ label: "Self-check", url: `${base}/rounds/`, fetchedAt: checkedAt });
    else missing.push({ label: "Self-check", url: `${base}/rounds/`, reason: "the check files could not be read" });
  }

  // The gateway is an evidence figure only when it is open; "not open yet" is said once, in the
  // path to revenue. A gateway that should answer and does not is still listed as missing.
  if (gateway.state === "open") {
    figures.push({ label: "Gateway", value: gatewayWord(gateway), note: `${gateway.health.budgetLeftToday} miner calls left today` });
    sources.push({ label: "Gateway", url: `${gateway.url}/health`, fetchedAt: gateway.fetchedAt });
  } else if (gateway.state !== "not-open") {
    missing.push({ label: "Gateway", url: `${gateway.url}/health`, reason: gateway.reason });
  }

  const verdict = stamps.find((x) => x.basis === "verdict");
  const chip = verdict
    ? { round: verdict.round, word: verdict.stamp.word, fetchedAt: verdict.fetchedAt, newest: verdict.round === newest?.round }
    : newest
      ? { round: newest.round, word: null, fetchedAt: stamps[0]?.fetchedAt ?? null, newest: true }
      : null;

  const times = sources.map((x) => x.fetchedAt).sort();
  return {
    chip,
    newestRound: newest?.round ?? null,
    verdicts: stamps.filter((x) => x.basis === "verdict").length,
    cells: matchCells(stamps),
    figures,
    sources,
    missing,
    fetchedAt: times.at(-1) ?? null,
  };
}

/** What the receipt's corner shows for its round. A stamp only for a real verdict (MATCH or
 * MISMATCH), or NOT CONFIRMED when the read failed, as the round pages do; a round with no
 * verdict yet, or one the index cannot vouch for, gets a note instead. */
export function receiptVerdictFor(round: number, index: Live<RoundIndex>, st: RoundStamp | null): ReceiptVerdict {
  if (!index.ok) return { kind: "none", note: `Round ${round}'s self-check is not shown: the validator's files could not be read.` };
  const entry = index.data.entries.find((e) => e.round === round);
  if (!entry || !st) return { kind: "none", note: `Round ${round} is not in the published index, so no stamp is shown.` };
  if (st.basis === "none") {
    const why = st.stamp.detail.charAt(0).toLowerCase() + st.stamp.detail.slice(1);
    return { kind: "none", note: `Round ${round} has no self-check verdict: ${why}.` };
  }
  return { kind: "stamp", word: st.stamp.word, label: st.basis === "unconfirmed" ? "NOT CONFIRMED" : undefined, sha: entry.sha256 };
}
