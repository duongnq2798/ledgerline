import type { ReactNode } from "react";
import { SectionHead } from "./SectionHead";
import s from "./PageHead.module.css";

/** The page's h1 in the ledger treatment. `index` and `label` add the entry line ("02 /
 * LEADERBOARD") and `status` a StatusChip; pages that pass only a title and a lead render as
 * before, in the serif. */
export function PageHead({
  title,
  children,
  index,
  label,
  status,
}: {
  title: string;
  children?: ReactNode;
  index?: string;
  label?: string;
  status?: ReactNode;
}) {
  return (
    <div className={s.head}>
      <SectionHead as="h1" index={index} label={label} title={title} />
      {status && <div className={s.status}>{status}</div>}
      {children && <p className="lead">{children}</p>}
    </div>
  );
}
