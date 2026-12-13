import { Fragment } from "react";
import { commandSegments } from "@/lib/format";
import { CopyButton } from "./CopyButton";
import s from "./CommandBlock.module.css";

/** The text with a break opportunity (<wbr>, which adds no character) after each slash, so a
 * URL too wide for the box breaks at a path boundary first. */
function withSlashBreaks(text: string) {
  const parts = text.split("/");
  return parts.map((p, k) => (
    <Fragment key={k}>
      {p}
      {k < parts.length - 1 && (
        <>
          /<wbr />
        </>
      )}
    </Fragment>
  ));
}

/** A mono block with a copy button (spec §4). The text is a real command, never edited for show.
 * Multi-line shell text and output are never wrapped: they scroll inside their box. A one-line
 * command is shown as its flag groups (commandSegments), which wrap between groups, with a hanging
 * indent, when the box is too narrow (F14): no character is added, so a selection copies the same
 * line. `wrap` is for prose-like JSON, where long strings break at the box edge on screen; the
 * copied text is the same. Copy copies exactly this text. The button and
 * its message sit under the text, so a message can never squeeze it. The frame is a full hairline
 * with a mono tab on its top edge naming what the text is: SHELL, JSON for `wrap` blocks (every
 * wrapped block is JSON), or OUTPUT for `kind="output"`, a command's printed output, whose button
 * reads "Copy the output" so it is never mistaken for a command to run. */
export function CommandBlock({
  caption,
  text,
  copyLabel,
  wrap = false,
  kind = "command",
}: {
  caption: string;
  text: string;
  copyLabel: string;
  wrap?: boolean;
  kind?: "command" | "output";
}) {
  const output = kind === "output";
  const groups = !wrap && !output ? commandSegments(text) : null;
  const cls = wrap ? `${s.pre} ${s.wrapped}` : groups ? `${s.pre} ${s.flags}` : s.pre;
  return (
    <figure className={s.block}>
      <figcaption className={s.caption}>{caption}</figcaption>
      <div className={s.frame}>
        <span className={s.tab} aria-hidden="true">
          {wrap ? "JSON" : output ? "OUTPUT" : "SHELL"}
        </span>
        <pre className={cls} tabIndex={0} role="region" aria-label={`Text of ${copyLabel}`}>
          <code>
            {groups
              ? groups.map((g, k) => (
                  <Fragment key={k}>
                    {k > 0 && " "}
                    <span className={s.seg}>{withSlashBreaks(g)}</span>
                  </Fragment>
                ))
              : text}
          </code>
        </pre>
        <div className={s.actions}>
          <CopyButton text={text} label={copyLabel} cta={output ? "Copy the output" : undefined} />
        </div>
      </div>
    </figure>
  );
}
