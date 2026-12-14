/** Leaderboard views: emission shares and copy-cluster groups. Pure; no row is ever dropped. */
import type { Leaderboard, LeaderboardRow } from "@/lib/parse";

export interface ClusterGroup {
  key: string; // `c${cluster}`, or `uid-${uid}` for a row without a cluster
  cluster: number | null;
  rows: LeaderboardRow[];
  share: number | null; // null when no member has a weight
  winnerPool: boolean; // true when any member is in the winner pool
}

/** uid -> share of the emission in [0, 1]. Weighted rows sum to 1; null weight (or no weight at all) is null. */
export function shares(rows: readonly LeaderboardRow[]): Map<number, number | null> {
  const total = rows.reduce((a, r) => a + (r.weightU16 ?? 0), 0);
  return new Map(rows.map((r) => [r.uid, r.weightU16 === null || total <= 0 ? null : r.weightU16 / total]));
}

const bySkill = (a: LeaderboardRow, b: LeaderboardRow) => b.skill - a.skill || a.uid - b.uid;

export function groupByCluster(rows: readonly LeaderboardRow[]): ClusterGroup[] {
  const sh = shares(rows);
  const buckets = new Map<string, LeaderboardRow[]>();
  for (const r of rows) {
    const key = r.cluster === null ? `uid-${r.uid}` : `c${r.cluster}`;
    const list = buckets.get(key);
    if (list) list.push(r);
    else buckets.set(key, [r]);
  }
  const groups: ClusterGroup[] = [...buckets].map(([key, members]) => {
    members.sort(bySkill);
    const weighted = members.map((m) => sh.get(m.uid) ?? null).filter((s): s is number => s !== null);
    return {
      key,
      cluster: members[0]!.cluster,
      rows: members,
      share: weighted.length ? weighted.reduce((a, s) => a + s, 0) : null,
      winnerPool: members.some((m) => m.winnerPool),
    };
  });
  return groups.sort((a, b) => {
    if (a.share !== b.share) {
      if (a.share === null) return 1;
      if (b.share === null) return -1;
      return b.share - a.share;
    }
    return bySkill(a.rows[0]!, b.rows[0]!);
  });
}

export function pct(x: number | null): string {
  return x === null ? "—" : `${(x * 100).toFixed(1)}%`;
}

export type SortKey = "share" | "skill" | "uid";

export function sortRows(
  rows: readonly LeaderboardRow[],
  key: SortKey,
  sh: Map<number, number | null>,
): LeaderboardRow[] {
  const share = (r: LeaderboardRow) => sh.get(r.uid) ?? null;
  return [...rows].sort((a, b) => {
    if (key === "uid") return a.uid - b.uid;
    if (key === "share") {
      const x = share(a), y = share(b);
      if (x !== y) return x === null ? 1 : y === null ? -1 : y - x;
    }
    return bySkill(a, b);
  });
}

/** One table row: the parsed row plus what the page shows beside it. Serializable (it crosses into
 * the sort island). */
export interface BoardRow {
  row: LeaderboardRow;
  share: number | null;
  role: string | null; // from the committed hotkey -> role mapping; null for an unknown hotkey
  muted: boolean; // skill 0 and no weight: kept in place, drawn quietly
}

export interface BoardGroup {
  key: string;
  cluster: number | null;
  label: string; // "Cluster #2 · 4 members · 33.2% of emission · winner pool"
  members: BoardRow[];
  share: number | null;
  winnerPool: boolean;
}

export interface BoardView {
  groups: BoardGroup[]; // highest share first
  rows: BoardRow[]; // every row once, in the board's own order
}

/** `rank` is the group's place among the clusters in the displayed order (1 = highest share), not
 * the validator's own cluster id, so the labels read #1, #2, #3 down the page. */
function groupLabel(g: { cluster: number | null; rows: unknown[]; share: number | null; winnerPool: boolean }, rank: number): string {
  const n = g.rows.length;
  return [
    g.cluster === null ? "No cluster" : `Cluster #${rank}`,
    `${n} member${n === 1 ? "" : "s"}`,
    g.share === null ? "no weight set" : `${pct(g.share)} of emission`,
    ...(g.winnerPool ? ["winner pool"] : []),
  ].join(" · ");
}

/** What the leaderboard page renders: cluster groups with a subtotal and member rows, plus the flat
 * row list the sort island reorders. Every row appears in `groups` exactly once. */
export function boardView(board: Leaderboard, roles: Readonly<Record<string, string>>): BoardView {
  const sh = shares(board.rows);
  const make = (r: LeaderboardRow): BoardRow => ({
    row: r,
    share: sh.get(r.uid) ?? null,
    role: Object.hasOwn(roles, r.hotkey) ? roles[r.hotkey]! : null,
    muted: r.skill === 0 && (r.weightU16 ?? 0) === 0,
  });
  const byUid = new Map(board.rows.map((r) => [r.uid, make(r)]));
  let rank = 0;
  const groups = groupByCluster(board.rows).map((g): BoardGroup => ({
    key: g.key,
    cluster: g.cluster,
    label: groupLabel(g, g.cluster === null ? 0 : ++rank),
    members: g.rows.map((r) => byUid.get(r.uid)!),
    share: g.share,
    winnerPool: g.winnerPool,
  }));
  return { groups, rows: board.rows.map((r) => byUid.get(r.uid)!) };
}

/** A sort header's aria-sort: the active key is ascending for uid and descending for share and skill. */
export function ariaSort(active: SortKey | null, key: SortKey): "ascending" | "descending" | "none" {
  return active !== key ? "none" : key === "uid" ? "ascending" : "descending";
}

const SORT_WORD: Record<SortKey, string> = { uid: "UID, lowest first", share: "share, highest first", skill: "skill, highest first" };

export interface BoardState {
  grouped: boolean; // the cluster grouping (true) or a flat sorted list (false)
  statusText: string; // the live-region sentence
  aria: Record<SortKey, "ascending" | "descending" | "none">;
}

/** Everything the sort island shows that depends on the sort: `null` is the grouped view.
 * `interactive` is true once the page has hydrated (before that nothing can be pressed). */
export function boardState(sort: SortKey | null, interactive: boolean): BoardState {
  return {
    grouped: sort === null,
    statusText:
      sort === null
        ? `Grouped by cluster, highest share first.${interactive ? " Choose UID, Share or Skill to sort every row on its own." : ""}`
        : `Sorted by ${SORT_WORD[sort]}, clusters not grouped.`,
    aria: { uid: ariaSort(sort, "uid"), share: ariaSort(sort, "share"), skill: ariaSort(sort, "skill") },
  };
}
