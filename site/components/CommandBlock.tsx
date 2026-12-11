import { CopyButton } from "./CopyButton";
import s from "./CommandBlock.module.css";

/** A mono block with a copy button (spec §4). The text is a real command, never edited for show. */
export function CommandBlock({ caption, text, copyLabel }: { caption: string; text: string; copyLabel: string }) {
  return (
    <figure className={s.block}>
      <figcaption className={s.caption}>{caption}</figcaption>
      <div className={s.frame}>
        <pre className={s.pre} tabIndex={0}>
          <code>{text}</code>
        </pre>
        <div className={s.actions}>
          <CopyButton text={text} label={copyLabel} />
        </div>
      </div>
    </figure>
  );
}
