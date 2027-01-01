import { pct } from "@/lib/board";
import type { ShareSide, ShareStory } from "@/lib/content";
import { payoutSentence, shareLegend, shareMoral, shareSentence } from "@/lib/words";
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

/** What the bar labels mean (F18): operator, vlm-b, noisy and floor, before anything that uses the
 * names. The home page shows it on its own, ahead of the fleet sentence; /leaderboard inside ShareBar. */
export function ShareLegend({ story }: { story: ShareStory }) {
  return (
    <dl className={s.legend}>
      {shareLegend(story).map(([term, meaning]) => (
        <div key={term}>
          <dt>{term}</dt>
          <dd>{meaning}</dd>
        </div>
      ))}
    </dl>
  );
}

/** The share story (spec §6.2): the operator's total share and vlm-b's, in the weight-set round
 * before the noisy copy was linked and the one after, from the committed JSON. What the change
 * means leads, as one computed line (F17); the percentages live on the bars only. The after bar
 * marks where the operator's share ended before; under the bars, the payout rule says why the
 * operator still has its share (F1). `legend` false when the page shows ShareLegend itself;
 * `specimenRound` names that round where a side is it (F3). */
export function ShareBar({ story, legend = true, specimenRound }: { story: ShareStory; legend?: boolean; specimenRound?: number }) {
  const { before, after } = story;
  const linked = (x: ShareSide) => (x.noisyLinked ? "noisy linked" : "noisy not linked");
  const round = (x: ShareSide) => (x.round === specimenRound ? `The specimen round (${x.round})` : `Round ${x.round}`);
  const lead = shareMoral(story) ?? shareSentence(story);
  const payout = payoutSentence(story);
  return (
    <figure className={s.figure}>
      <p className={s.moral}>{lead}</p>
      <Bar side={before} title={`${round(before)}, ${linked(before)}`} />
      <Bar side={after} title={`${round(after)}, ${linked(after)}`} mark={before.operatorShare} />
      {payout && <p className={s.payout}>{payout}</p>}
      {legend && <ShareLegend story={story} />}
      <figcaption className={s.caption}>
        Shares of the miners&rsquo; emission, from the published logs of rounds {before.round} and {after.round}. The dashed line
        marks where the operator&rsquo;s share ended in round {before.round}.
      </figcaption>
    </figure>
  );
}
