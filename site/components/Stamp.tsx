import Link from "next/link";
import type { StampWord } from "@/lib/verdict";
import s from "./Stamp.module.css";

const tone = (word: StampWord) => (word === "NOT CHECKED" ? "" : s[word]);

/** The verdict over the round it is about, pressed as on the home page's sheet. With `href` (the
 * round's page) the stamp is a link with a visible focus ring; only the round's own page leaves it
 * out. `subject` says what happened to the round ("round 135 recomputed"), so a stamp beside other
 * content never reads as its verdict (F1). The log's sha256 is the stamp's title. */
export function Stamp({
  round,
  word,
  sha,
  large = false,
  label,
  href,
  subject,
}: {
  round: number;
  word: StampWord;
  sha: string;
  large?: boolean;
  label?: string;
  href?: string;
  subject?: string;
}) {
  const stamp = (
    <p className={`${s.stamp} ${tone(word)} ${large ? s.large : ""}`} title={`log sha256 ${sha}`}>
      <b>{label ?? word}</b> <span>{`round ${round}${subject ? ` ${subject}` : ""}`}</span>
    </p>
  );
  return href ? (
    <Link className={s.link} href={href}>
      {stamp}
    </Link>
  ) : (
    stamp
  );
}

/** `label` replaces the printed word (e.g. "NOT CONFIRMED") without changing the tone. */
export function StampWordTag({ word, label }: { word: StampWord; label?: string }) {
  return <span className={`${s.inline} ${tone(word)}`}>{label ?? word}</span>;
}
