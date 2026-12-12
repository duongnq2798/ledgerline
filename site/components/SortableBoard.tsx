"use client";

import { useRef, useState, useSyncExternalStore } from "react";
import { ariaSort, pct, sortRows, type BoardGroup, type BoardRow, type SortKey } from "@/lib/board";
import { fixed4 } from "@/lib/format";
import { Hotkey } from "./Hotkey";
import { LedgerTable } from "./LedgerTable";
import s from "./SortableBoard.module.css";

const noop = () => () => {};

const SORTS: { key: SortKey; label: string }[] = [
  { key: "uid", label: "UID" },
  { key: "share", label: "Share" },
  { key: "skill", label: "Skill" },
];
const SORT_WORD: Record<SortKey, string> = { uid: "UID, lowest first", share: "share, highest first", skill: "skill, highest first" };

function Row({ m }: { m: BoardRow }) {
  const r = m.row;
  return (
    <tr className={m.muted ? s.muted : undefined}>
      <td className="n">{r.uid}</td>
      <td className={s.role}>{m.role !== null && <span className={s.chip}>{m.role}</span>}</td>
      <td className="n">
        {/* The raw value is in the title (hover) and in text for screen readers; keyboard and touch
            readers get it from the hidden text. */}
        <span title={r.weightU16 === null ? "No weight set" : `Submitted weight ${r.weightU16} of 65535 (u16)`}>
          {pct(m.share)}
          <span className="visually-hidden">{r.weightU16 === null ? ", no weight set" : `, submitted weight ${r.weightU16} of 65535`}</span>
        </span>
      </td>
      <td className="n">{fixed4(r.skill)}</td>
      <td>
        <Hotkey value={r.hotkey} what={`hotkey of uid ${r.uid}`} />
      </td>
      <td className="n">
        {r.validDocs}/{r.docs}
      </td>
      <td className="n">{r.medianLatencyS === null ? "none" : `${r.medianLatencyS.toFixed(1)} s`}</td>
    </tr>
  );
}

/** The leaderboard table. The first render is the cluster grouping (subtotal row, then members),
 * which is also the HTML the server sends, so it reads fully without JavaScript. Once hydrated, the
 * UID, Share and Skill headers become sort buttons: one switches to a flat sorted list, and
 * "Group by cluster" returns to the grouping. */
export function SortableBoard({
  name,
  caption,
  groups,
  rows,
}: {
  name: string;
  caption: React.ReactNode;
  groups: BoardGroup[];
  rows: BoardRow[];
}) {
  const hydrated = useSyncExternalStore(noop, () => true, () => false);
  const [sort, setSort] = useState<SortKey | null>(null);
  const first = useRef<HTMLButtonElement>(null);
  // The regroup button unmounts when pressed, so focus moves to the first sort header.
  const regroup = () => {
    setSort(null);
    first.current?.focus();
  };

  const flat = (() => {
    if (sort === null) return [];
    const byUid = new Map(rows.map((m) => [m.row.uid, m]));
    const sh = new Map(rows.map((m) => [m.row.uid, m.share]));
    return sortRows(rows.map((m) => m.row), sort, sh).map((r) => byUid.get(r.uid)!);
  })();

  const th = (key: SortKey, label: string, numeric: boolean) => (
    <th scope="col" className={numeric ? "n" : undefined} aria-sort={ariaSort(sort, key)}>
      {hydrated ? (
        <button type="button" className={s.sort} onClick={() => setSort(key)} ref={key === "uid" ? first : undefined}>
          {label}
          <span aria-hidden="true" className={s.arrow}>
            {sort === key ? (key === "uid" ? "↑" : "↓") : ""}
          </span>
        </button>
      ) : (
        label
      )}
    </th>
  );

  return (
    <div className={s.board}>
      <div className={s.bar}>
        <p className={s.status} role="status">
          {sort === null
            ? `Grouped by cluster, highest share first.${hydrated ? " Choose UID, Share or Skill to sort every row on its own." : ""}`
            : `Sorted by ${SORT_WORD[sort]}, clusters not grouped.`}
        </p>
        {sort !== null && (
          <button type="button" className={s.regroup} onClick={regroup}>
            Group by cluster
          </button>
        )}
      </div>
      <LedgerTable
        name={name}
        caption={caption}
        bodies
        head={
          <tr>
            {th("uid", "UID", true)}
            <th scope="col">Role</th>
            {th("share", "Share", true)}
            {th("skill", "Skill", true)}
            <th scope="col">Hotkey</th>
            <th scope="col" className="n">Valid docs</th>
            <th scope="col" className="n">Median latency</th>
          </tr>
        }
      >
        {sort === null ? (
          groups.map((g) => (
            <tbody key={g.key} className={s.group}>
              <tr className={s.subtotal}>
                <th scope="rowgroup" colSpan={7}>
                  <span className={s.label}>{g.label}</span>
                </th>
              </tr>
              {g.members.map((m) => (
                <Row key={m.row.uid} m={m} />
              ))}
            </tbody>
          ))
        ) : (
          <tbody>
            {flat.map((m) => (
              <Row key={m.row.uid} m={m} />
            ))}
          </tbody>
        )}
      </LedgerTable>
    </div>
  );
}
