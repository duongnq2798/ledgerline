import Link from "next/link";
import { Fragment } from "react";
import type { StampWord } from "@/lib/verdict";
import { statusText } from "@/lib/words";
import { AsOf } from "./AsOf";
import s from "./StatusChip.module.css";

/** The live status chip (spec §3.1): "Live on testnet · netuid 697 · latest round 140 · MATCH", a link
 * to that round. `word` is the round's current verdict; null (stale or missing data) reads "not
 * checked". The check's age shows on hover and focus, and is part of the link's text. The square
 * repeats the verdict's colour; the word always carries it. */
export function StatusChip({
  round,
  word,
  href,
  fetchedAt,
  newest = true,
}: {
  round: number;
  word: StampWord | null;
  href: string;
  fetchedAt: string | null;
  /** False when a newer round is published but not checked yet: "latest checked round". */
  newest?: boolean;
}) {
  const tone = word === "MATCH" ? s.match : word === "MISMATCH" ? s.mismatch : s.none;
  return (
    <Link className={s.chip} href={href}>
      <span className={`${s.mark} ${tone}`} aria-hidden="true" />
      {/* When the chip wraps, it breaks between the parts, never inside one ("latest round 135"). */}
      <span>
        {statusText(round, word, newest)
          .split(" · ")
          .map((part, k) => (
            <Fragment key={k}>
              {k > 0 && " · "}
              <span className={s.part}>{part}</span>
            </Fragment>
          ))}
      </span>
      {fetchedAt && (
        <span className={s.age}>
          <span className="visually-hidden">, </span>
          <AsOf at={fetchedAt} verb="checked" end="" />
        </span>
      )}
    </Link>
  );
}
