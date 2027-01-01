import type { ReactNode } from "react";
import { MatchStamp, Sheet } from "./Story";
import s from "./Story.module.css";

/** The marked page with its stamp, filling the box it is given. A picture: what it shows is said in
 * the text beside it. */
export function StampedSheet() {
  return (
    <div className={s.closeDesk} aria-hidden="true">
      <Sheet header />
      <MatchStamp />
    </div>
  );
}

/** The page's last scene: back at the desk, the same page with its marks, stamped. It lies still. */
export function Close({ children }: { children: ReactNode }) {
  return (
    <section className={s.close} aria-labelledby="h-close">
      <div className={s.closeText}>{children}</div>
      <StampedSheet />
    </section>
  );
}
