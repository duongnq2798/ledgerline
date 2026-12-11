import { type ReactNode, useId } from "react";
import s from "./LedgerTable.module.css";

/** `head` and `children` are a <thead> row and <tbody> rows; number cells take className="n".
 * `caption` is the table's name and its source-and-age line. It sits above the scroll box, so a
 * wide table scrolls inside its box and the line stays whole. */
export function LedgerTable({ caption, head, children }: { caption: ReactNode; head: ReactNode; children: ReactNode }) {
  const id = useId();
  return (
    <div className={s.table}>
      <p className={s.caption} id={id}>
        {caption}
      </p>
      <div className={s.scroll} role="region" aria-labelledby={id} tabIndex={0}>
        <table aria-labelledby={id}>
          <thead>{head}</thead>
          <tbody>{children}</tbody>
        </table>
      </div>
    </div>
  );
}
