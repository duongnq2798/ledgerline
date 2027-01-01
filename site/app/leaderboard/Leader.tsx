import type { BoardView } from "@/lib/board";
import { pct } from "@/lib/board";
import { fixed4 } from "@/lib/format";
import s from "./leaderboard.module.css";

/** The first line of the ledger: the cluster with the highest share, told by its most skilled
 * member. Null when no weight is set, so nobody is called a leader without one. */
export function leaderOf(view: BoardView) {
  const top = view.groups[0];
  const best = top?.members[0];
  if (!top || !best || !top.share) return null;
  return {
    uid: best.row.uid,
    who: best.role === null ? "run by someone else" : `ours, ${best.role}`,
    linked: top.members.length - 1,
    share: top.share,
    skill: best.row.skill,
    validDocs: best.row.validDocs,
    docs: best.row.docs,
    latency: best.row.medianLatencyS,
  };
}

/** That line on a strip of paper, on the desk of the home page. The share is of the weight set at
 * `weightsRound`; the other figures come from `round`, the newest one published. */
export function Leader({ view, round, weightsRound }: { view: BoardView; round: number; weightsRound: number }) {
  const l = leaderOf(view);
  if (!l) return null;
  return (
    <section className={s.desk} aria-labelledby="leader">
      <div className="wrap">
        <h2 id="leader" className={s.deskTitle}>
          Highest share of the weight set at round {weightsRound}
          {round !== weightsRound && <span>Skill, answers and latency: round {round}</span>}
        </h2>
        <div className={s.slip}>
          <p className={s.who}>
            <b>uid {l.uid}</b>
            <span>
              {l.who}
              {l.linked > 0 && `, paid with ${l.linked} linked hotkey${l.linked === 1 ? "" : "s"}`}
            </span>
          </p>
          <dl className={s.entries}>
            <div className={s.share}>
              <dt>Share</dt>
              <dd>{pct(l.share)}</dd>
            </div>
            <div>
              <dt>Skill</dt>
              <dd>{fixed4(l.skill)}</dd>
            </div>
            <div>
              <dt>Valid answers</dt>
              <dd>
                {l.validDocs}/{l.docs}
              </dd>
            </div>
            {l.latency !== null && (
              <div>
                <dt>Median latency</dt>
                <dd>{l.latency.toFixed(1)} s</dd>
              </div>
            )}
          </dl>
        </div>
      </div>
    </section>
  );
}
