import { pct } from "@/lib/board";
import type { ShareSide, ShareStory } from "@/lib/content";
import { shareLegend, shareMoral, shareSentence } from "@/lib/words";
import s from "./ShareBar.module.css";

const width = (x: number) => `${(Math.max(0, Math.min(1, x)) * 100).toFixed(2)}%`;

function Bar({ side, title, mark }: { side: ShareSide; title: string; mark?: number }) {
  const rest = Math.max(0, 1 - side.operatorShare - side.vlmBShare);
  const name = `${title}: operator ${pct(side.operatorShare)}, vlm-b ${pct(side.vlmBShare)}${rest >= 0.0005 ? `, others ${pct(rest)}` : ""}`;
  return (
    <div className={s.row}>
      <p className={s.title}>{title}</p>
      <div className={s.labels} aria-hidden="true">
        <span>
          operator <span className={s.num}>{pct(side.operatorShare)}</span>
        </span>
        <span>
          vlm-b <span className={s.num}>{pct(side.vlmBShare)}</span>
        </span>
      </div>
      <div className={s.bar} role="img" aria-label={name}>
        <span className={s.operator} style={{ width: width(side.operatorShare) }} />
        <span className={s.vlmb} style={{ width: width(side.vlmBShare) }} />
        {rest >= 0.0005 && <span className={s.rest} style={{ width: width(rest) }} />}
        {mark !== undefined && <span className={s.was} style={{ left: width(mark) }} />}
      </div>
    </div>
  );
}

/** The share story (spec §6.2): the operator's total share and vlm-b's, in the weight-set round
 * before the noisy copy was linked and the one after, from the committed JSON. A legend first says
 * what the names mean; the after bar marks where the operator's share ended before; the caption
 * ends with what the change means, computed from the same JSON. */
export function ShareBar({ story }: { story: ShareStory }) {
  const { before, after } = story;
  const linked = (x: ShareSide) => (x.noisyLinked ? "noisy linked" : "noisy not linked");
  const moral = shareMoral(story);
  return (
    <figure className={s.figure}>
      <dl className={s.legend}>
        {shareLegend(story).map(([term, meaning]) => (
          <div key={term}>
            <dt>{term}</dt>
            <dd>{meaning}</dd>
          </div>
        ))}
      </dl>
      <Bar side={before} title={`Round ${before.round}, ${linked(before)}`} />
      <Bar side={after} title={`Round ${after.round}, ${linked(after)}`} mark={before.operatorShare} />
      <figcaption className={s.caption}>
        {shareSentence(story)} The dashed line marks where the operator&apos;s share ended in round {before.round}. Shares
        of the miners&apos; emission, from the two rounds&apos; published logs.{moral && ` ${moral}`}
      </figcaption>
    </figure>
  );
}
