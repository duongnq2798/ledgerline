import Link from "next/link";
import type { StampWord } from "@/lib/verdict";
import { statusText } from "@/lib/words";
import { AsOf } from "./AsOf";
import s from "./StatusChip.module.css";

/** The chip's unbreakable parts: the round and its verdict are one. */
export function chipParts(text: string): string[] {
  const parts = text.split(" · ");
  return parts.length < 2 ? parts : [...parts.slice(0, -2), parts.slice(-2).join(" · ")];
}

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
      {/* When the chip wraps, it breaks between the parts, never inside one, and the round stays
          with its verdict ("latest round 135 · MATCH"). No line ends or starts with a separator:
          the dot is drawn in the gap before each part and clipped when the part starts a line.
          The text separator is for screen readers. */}
      <span className={s.parts}>
        {chipParts(statusText(round, word, newest)).map((part, k) => (
          <span className={s.part} key={k}>
            {k > 0 && <span className="visually-hidden"> · </span>}
            {part}
          </span>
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
