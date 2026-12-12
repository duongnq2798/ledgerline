import type { ReactNode } from "react";
import s from "./Figures.module.css";

export interface Figure {
  label: string;
  value: ReactNode;
  note?: ReactNode;
}

export function Figures({ items, source }: { items: Figure[]; source: ReactNode }) {
  return (
    <div className={s.strip}>
      <dl className={s.figures}>
        {items.map((f) => (
          <div className={s.figure} key={f.label}>
            <dt className={s.label}>{f.label}</dt>
            <dd className={s.value}>{f.value}</dd>
            {f.note && <dd className={s.note}>{f.note}</dd>}
          </div>
        ))}
      </dl>
      <p className={s.source}>{source}</p>
    </div>
  );
}
