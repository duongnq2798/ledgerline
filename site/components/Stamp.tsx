import Link from "next/link";
import { shortSha } from "@/lib/format";
import type { StampWord } from "@/lib/verdict";
import s from "./Stamp.module.css";

const tone = (word: StampWord) => (word === "NOT CHECKED" ? "" : s[word]);

/** ROUND n / verdict word / short sha. `sha` is the log's sha256 from rounds/index.json. With
 * `href` (the round's page) the stamp is a link with a visible focus ring; only the round's own
 * page leaves it out. */
export function Stamp({
  round,
  word,
  sha,
  large = false,
  label,
  href,
}: {
  round: number;
  word: StampWord;
  sha: string;
  large?: boolean;
  label?: string;
  href?: string;
}) {
  const stamp = (
    <p className={`${s.stamp} ${tone(word)} ${large ? s.large : ""}`}>
      <span className={s.round}>Round {round}</span>
      <span className={s.word}>{label ?? word}</span>
      <span className={s.sha}>sha256 {shortSha(sha)}</span>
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
