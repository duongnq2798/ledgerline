import { shortKey } from "@/lib/format";
import { CopyButton } from "./CopyButton";
import s from "./Hotkey.module.css";

/** A shortened ss58 key with the full value on hover, for screen readers, and on copy. */
export function Hotkey({ value, what }: { value: string; what: string }) {
  return (
    <span className={s.key}>
      <code title={value}>
        <span aria-hidden="true">{shortKey(value)}</span>
        <span className="visually-hidden">{value}</span>
      </code>
      <CopyButton
        text={value}
        label={what}
        floating
        icon
        advice="Could not copy. The key shown is shortened; the full key is in leaderboard.json, named above the table."
      />
    </span>
  );
}
