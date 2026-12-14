import Link from "next/link";
import type { IndexEntry } from "@/lib/parse";
import { noEarlierRound } from "@/lib/words";
import s from "./HashChain.module.css";

/** The sha256 of round i's log and of round i-1's, full length (never shortened for comparison). */
export function HashChain({ entry, prev }: { entry: IndexEntry; prev: IndexEntry | undefined }) {
  return (
    <ol className={s.chain} aria-label="Hash chain">
      <li className={s.link}>
        <span className={s.label}>Round {entry.round} log, sha256 of the uncompressed log</span>
        <span className={s.hash}>{entry.sha256}</span>
      </li>
      <li className={s.link}>
        {prev ? (
          <>
            <span className={s.label}>
              Round <Link href={`/rounds/${prev.round}`}>{prev.round}</Link> log, sha256 of the uncompressed log
            </span>
            <span className={s.hash}>{prev.sha256}</span>
          </>
        ) : (
          <span className={s.label}>{noEarlierRound(entry.round)}</span>
        )}
      </li>
    </ol>
  );
}
