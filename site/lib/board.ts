/** Leaderboard views: emission shares and copy-cluster groups. Pure; no row is ever dropped. */
import type { LeaderboardRow } from "@/lib/parse";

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
