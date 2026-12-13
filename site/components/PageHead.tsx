import type { ReactNode } from "react";
import { SectionHead } from "./SectionHead";
import s from "./PageHead.module.css";

/** The page's h1 in the ledger treatment (serif title on a hairline), then an optional `status`
 * (a StatusChip) and the lead. */
export function PageHead({ title, children, status }: { title: string; children?: ReactNode; status?: ReactNode }) {
  return (
    <div className={s.head}>
      <SectionHead as="h1" title={title} />
      {status && <div className={s.status}>{status}</div>}
      {children && <p className="lead">{children}</p>}
    </div>
  );
}
