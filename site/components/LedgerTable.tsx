import type { ReactNode } from "react";
import s from "./LedgerTable.module.css";

/** `head` and `children` are a <thead> row and <tbody> rows; number cells take className="n". */
export function LedgerTable({ caption, head, children }: { caption: ReactNode; head: ReactNode; children: ReactNode }) {
  return (
    <div className={s.scroll} role="region" aria-label="Scrollable table" tabIndex={0}>
      <table className={s.table}>
        <caption className={s.caption}>{caption}</caption>
        <thead>{head}</thead>
        <tbody>{children}</tbody>
      </table>
    </div>
  );
}
