import { code } from "@/components/live/codes";
import { type RoundFacts, schemaName, whoIs } from "@/lib/desk";
import s from "./Results.module.css";

const mean = (xs: readonly number[]) => xs.reduce((a, b) => a + b, 0) / Math.max(1, xs.length);
const score = (thousandths: number) => (thousandths / 1000).toFixed(3);

/** What the short words in the table stand for. */
const MEANS: Record<string, string> = {
  late: "no answer in time",
  size: "over the size limits",
  form: "not the form asked for",
  down: "miner not reached",
  sig: "signature not valid",
  err: "an error",
};

/** One published round as its log records it: a row per document, a column per miner, the best mean
 * first, and the means on the last line. */
export function Results({ facts, roles }: { facts: RoundFacts; roles: Readonly<Record<string, string>> }) {
  const miners = facts.miners
    .map((m) => ({ ...m, mean: mean(m.scores), ours: whoIs(m.uid, m.hotkey, roles).kind !== "outside" }))
    .sort((a, b) => b.mean - a.mean || a.uid - b.uid);
  const ours = miners.filter((m) => m.ours).length;
  const others = miners.length - ours;
  const words = [...new Set(miners.flatMap((m) => m.why.filter((w) => w !== "").map(code)))];
  return (
    <div className={s.results}>
      <p className={s.note}>
        {facts.docs.length} documents, {miners.length} miners, the best mean first. {ours} {ours === 1 ? "is" : "are"} ours, run as references
        and tests; {others} {others === 1 ? "is" : "are"} not ours. The top score is 1.000.
      </p>
      <div className={s.scroll} role="region" aria-label={`Scores of round ${facts.round}`} tabIndex={0}>
        <table className={s.table}>
          <caption className="visually-hidden">
            Round {facts.round}: the score of each miner on each document, and its mean
          </caption>
          <thead>
            <tr>
              <th scope="col">Document</th>
              {miners.map((m) => (
                <th key={m.uid} scope="col">
                  uid {m.uid}
                  <small>{m.ours ? "ours" : "not ours"}</small>
                </th>
              ))}
            </tr>
          </thead>
          <tbody>
            {facts.docs.map(([schema, tier], d) => (
              <tr key={d}>
                <th scope="row">
                  {schemaName(schema)} <small>{tier}</small>
                </th>
                {miners.map((m) => {
                  const why = m.why[d]!;
                  return (
                    <td key={m.uid} data-level={why || m.scores[d]! <= 0 ? "none" : m.scores[d] === 1000 ? "full" : undefined}>
                      {why ? code(why) : score(m.scores[d]!)}
                    </td>
                  );
                })}
              </tr>
            ))}
          </tbody>
          <tfoot>
            <tr>
              <th scope="row">Mean of the round</th>
              {miners.map((m) => (
                <td key={m.uid}>{score(m.mean)}</td>
              ))}
            </tr>
          </tfoot>
        </table>
      </div>
      {words.length > 0 && (
        <p className={s.key}>
          A word in place of a score means no valid answer came back.{" "}
          {words.map((w, k) => (
            <span key={w}>
              <code>{w}</code>: {MEANS[w]}
              {k < words.length - 1 ? ", " : "."}
            </span>
          ))}
        </p>
      )}
    </div>
  );
}
