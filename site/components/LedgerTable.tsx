import type { ReactNode } from "react";
import s from "./LedgerTable.module.css";

/** `head` and `children` are a <thead> row and <tbody> rows; number cells take className="n".
 * `name` is the table's caption and its region's name; `caption` is the visible source-and-age line. It sits above the scroll box, so a
 * wide table scrolls inside its box and the line stays whole. */
export function LedgerTable({ name, caption, head, children }: { name: string; caption: ReactNode; head: ReactNode; children: ReactNode }) {
  return (
    <div className={s.table}>
      <p className={s.caption}>
        {caption}
      </p>
      <div className={s.scroll} role="region" aria-label={name} tabIndex={0}>
        <table>
          <caption className="visually-hidden">{name}</caption>
          <thead>{head}</thead>
          <tbody>{children}</tbody>
        </table>
      </div>
    </div>
  );
}
