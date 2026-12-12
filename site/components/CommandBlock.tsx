import { CopyButton } from "./CopyButton";
import s from "./CommandBlock.module.css";

/** A mono block with a copy button (spec §4). The text is a real command, never edited for show
 * and, for shell text, never wrapped: it scrolls inside its box (`wrap` is for prose-like JSON,
 * where long strings break at the box edge on screen; the copied text is the same), and Copy copies exactly this text. The button and
 * its message sit under the text, so a message can never squeeze it. The frame is a full hairline
 * with a mono tab on its top edge naming what the text is: SHELL, or JSON for `wrap` blocks (every
 * wrapped block is JSON). */
export function CommandBlock({ caption, text, copyLabel, wrap = false }: { caption: string; text: string; copyLabel: string; wrap?: boolean }) {
  return (
    <figure className={s.block}>
      <figcaption className={s.caption}>{caption}</figcaption>
      <div className={s.frame}>
        <span className={s.tab} aria-hidden="true">
          {wrap ? "JSON" : "SHELL"}
        </span>
        <pre className={wrap ? `${s.pre} ${s.wrapped}` : s.pre} tabIndex={0} role="region" aria-label={`Text of ${copyLabel}`}>
          <code>{text}</code>
        </pre>
        <div className={s.actions}>
          <CopyButton text={text} label={copyLabel} />
        </div>
      </div>
    </figure>
  );
}
