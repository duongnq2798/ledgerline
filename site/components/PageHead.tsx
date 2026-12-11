import type { ReactNode } from "react";
import s from "./PageHead.module.css";

export function PageHead({ title, children }: { title: string; children?: ReactNode }) {
  return (
    <div className={s.head}>
      <h1>{title}</h1>
      {children && <p className="lead">{children}</p>}
    </div>
  );
}
