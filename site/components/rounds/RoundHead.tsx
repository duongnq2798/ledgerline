import type { ReactNode } from "react";
import { preload } from "react-dom";
import { StampedSheet } from "@/components/home/Close";
import { exhibit } from "@/lib/exhibit";
import s from "./RoundHead.module.css";

/** The head of the round pages: the title and its lead, and a stamp beside them. */
export function RoundHead({ title, stamp, children }: { title: string; stamp?: ReactNode; children?: ReactNode }) {
  return (
    <div className={`wrap ${s.head}`}>
      <div className={s.text}>
        <h1>{title}</h1>
        {children}
      </div>
      {stamp && <div className={s.stamp}>{stamp}</div>}
    </div>
  );
}

/** The head of the round the home page follows: the same marked page on the desk. The sheet carries
 * the MATCH stamp itself; with another verdict (`stamp`) it lies there without one. */
export function SheetHead({ title, stamp, children }: { title: string; stamp?: ReactNode; children: ReactNode }) {
  preload(exhibit.image, { as: "image", fetchPriority: "high" }); // the sheet is in the first view here
  return (
    <div className={s.open}>
      <div className={`${s.text} ${s.beside}`}>
        <h1>{title}</h1>
        {children}
        {stamp}
      </div>
      <div className={s.desk} data-bare={stamp ? "" : undefined}>
        <StampedSheet />
      </div>
    </div>
  );
}
