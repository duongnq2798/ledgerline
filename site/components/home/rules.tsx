import Link from "next/link";
import { REPO_URL } from "@/lib/config";
import { exhibit as x, FIELD_LABEL } from "@/lib/exhibit";
import { diffParts } from "@/lib/words";
import s from "./rules.module.css";
import type { Rule } from "./RuleTabs";

const hex = (v: string) => `${v.slice(0, 16)}…`;
const points = (n: number) => (n > 0 ? `+${n.toFixed(0)}` : `\u2212${Math.abs(n).toFixed(0)}`);
const list = (uids: number[]) => `${uids.slice(0, -1).join(", ")} and ${uids.at(-1)}`;

/** uid 11's header answers on the exhibit page, each with what the rule gave it. */
function FieldDiff() {
  const fields = x.marks.filter((m) => m.field in x.vlm.fields);
  return (
    <figure className={s.sheet}>
      <figcaption>
        uid {x.vlm.uid}&apos;s answer, round {x.round}, page {x.page}
      </figcaption>
      <table className={s.table}>
        <thead>
          <tr>
            <th scope="col">Field</th>
            <th scope="col">Truth and answer</th>
            <th scope="col" className={s.num}>
              Points
            </th>
          </tr>
        </thead>
        <tbody>
          {fields.map(({ field, truth }) => {
            const read = x.vlm.read[field];
            const d = diffParts(String(truth), String(read));
            const same = truth === read;
            return (
              <tr key={field}>
                <th scope="row">{FIELD_LABEL[field]}</th>
                <td className={s.mono}>
                  {same ? (
                    String(read)
                  ) : (
                    <span className={s.pair}>
                      <span>{String(truth)}</span>
                      <span>
                        {d.pre}
                        <mark>{d.b || "\u00a0"}</mark>
                        {d.post}
                      </span>
                    </span>
                  )}
                </td>
                <td className={`${s.num} ${s.mono}`}>{points(x.vlm.fields[field]!)}</td>
              </tr>
            );
          })}
        </tbody>
      </table>
    </figure>
  );
}

/** The five rules, each with the check that proves it. Every figure is round 1043's
 * (content/exhibit.json), the round the top of the page follows. */
export const rules: Rule[] = [
  {
    id: "truth",
    tab: "Exact truth",
    panel: (
      <>
        <h3>Exact truth, no judge</h3>
        <p>
          Every page is drawn from JSON the validator already holds. Amounts, numbers and dates must match exactly, names and
          addresses are scored by their character errors, and table rows are paired with the best-matching rows.
        </p>
        <FieldDiff />
        <p>
          A right value earns 1 and a blank earns 0. A wrong value costs a point, or three when it is one a payment depends on.
        </p>
        <p className={s.note}>
          Checked by <code>ground_truth</code> and <code>rescore</code>. <Link href="/be-the-miner">Score an answer yourself</Link>
        </p>
      </>
    ),
  },
  {
    id: "seed",
    tab: "Unpickable seed",
    panel: (
      <>
        <h3>A seed the validator can&apos;t pick</h3>
        <p>
          The validator commits the end of a hash chain before the first round, and each round reveals the link before it. That link
          is mixed with a drand pulse from after the commitment, so neither side can choose the pages.
        </p>
        <table className={s.table}>
          <caption className="visually-hidden">Seed inputs of round {x.round}</caption>
          <thead>
            <tr>
              <th scope="col">Round {x.round}</th>
              <th scope="col">Value</th>
              <th scope="col">Checked by</th>
            </tr>
          </thead>
          <tbody>
            <tr>
              <th scope="row">Chain value</th>
              <td className={s.mono}>{hex(x.chainValue)}</td>
              <td>
                <code>chain_link</code>
              </td>
            </tr>
            <tr>
              <th scope="row">drand pulse {x.drandRound}</th>
              <td className={s.mono}>{hex(x.drandRandomness)}</td>
              <td>
                <code>chain_drand</code>
              </td>
            </tr>
            <tr>
              <th scope="row">Seed</th>
              <td className={s.mono}>{hex(x.seed)}</td>
              <td>
                <code>seed</code>
              </td>
            </tr>
          </tbody>
        </table>
        <p className={s.note}>
          A picked seed cannot hash to the committed value, so <code>chain_link</code> prints FAIL.
        </p>
      </>
    ),
  },
  {
    id: "recompute",
    tab: "Recomputable rounds",
    panel: (
      <>
        <h3>Every round recomputable</h3>
        <p>The command ends in one word and one exit code, so a script can watch the validator as well as a person can.</p>
        <table className={s.table}>
          <caption className="visually-hidden">Exit codes of ledgerline verify</caption>
          <thead>
            <tr>
              <th scope="col">Exit</th>
              <th scope="col">What it means</th>
            </tr>
          </thead>
          <tbody>
            <tr>
              <td className={s.mono}>0</td>
              <td>
                <b>MATCH</b>: every check that ran agrees
              </td>
            </tr>
            <tr>
              <td className={s.mono}>1</td>
              <td>
                <b>MISMATCH</b>: at least one check printed FAIL
              </td>
            </tr>
            <tr>
              <td className={s.mono}>2</td>
              <td>Input error, such as a file whose sha256 differs from the index</td>
            </tr>
            <tr>
              <td className={s.mono}>3</td>
              <td>Inconclusive, never a pass</td>
            </tr>
          </tbody>
        </table>
        <p className={s.note}>A check that could not run is listed as skipped, never as passed.</p>
      </>
    ),
  },
  {
    id: "copies",
    tab: "Copies paid once",
    panel: (
      <>
        <h3>Copies share one pay</h3>
        <p>Three kinds of evidence put hotkeys in one cluster. A cluster is paid once, at its best member&apos;s skill.</p>
        <table className={s.table}>
          <caption className="visually-hidden">What linked our own test copies in round {x.round}</caption>
          <thead>
            <tr>
              <th scope="col">Evidence</th>
              <th scope="col">What it takes</th>
              <th scope="col">In round {x.round}</th>
            </tr>
          </thead>
          <tbody>
            <tr>
              {/* ledgerline/score/mechanism.py: identity_share 0.9, identity_min_docs 20, window 50. */}
              <th scope="row">Same answers</th>
              <td>At least 90% identical on at least 20 shared documents in the last 50 rounds</td>
              <td>
                uids {list(x.links.identity.uids)}: {x.links.identity.same} of {x.links.identity.docs} documents
              </td>
            </tr>
            <tr>
              {/* ledgerline/score/llr.py is_linked: LLR >= ln 1000 and >= 10 informative values. */}
              <th scope="row">Same rare mistakes</th>
              <td>At least 1,000 times likelier from copying than by chance, over at least 10 mistakes</td>
              <td>
                uid {x.links.llr.uids[0]}: {x.links.llr.mistakes} shared rare mistakes
              </td>
            </tr>
            <tr>
              <th scope="row">Same coldkey</th>
              <td>Hotkeys registered by one wallet</td>
              <td>uids 3, 4, 5 and 6, our floor miners</td>
            </tr>
          </tbody>
        </table>
        <p className={s.note}>
          Checked by <code>clusters</code> and <code>payout</code>. <a href={`${REPO_URL}/blob/main/docs/sim/results.md`}>What each link catches, in simulation</a>
        </p>
      </>
    ),
  },
  {
    id: "baseline",
    tab: "Paid above baseline",
    panel: (
      <>
        <h3>Paid only above baseline</h3>
        <p>
          The validator reads each page with plain OCR first. Skill is the accuracy above that: 0 is no better, 1 is every value
          right and fast.
        </p>
        <table className={s.table}>
          <caption className="visually-hidden">Our floor miners, and what round {x.round} paid them</caption>
          <thead>
            <tr>
              <th scope="col">Our floor miners</th>
              <th scope="col">Strategy</th>
              <th scope="col" className={s.num}>
                Share, round {x.round}
              </th>
            </tr>
          </thead>
          <tbody>
            {[
              [3, "the validator's own OCR"],
              [4, "random values"],
              [5, "the likeliest values, unread"],
              [6, "oversized answers"],
            ].map(([uid, what]) => (
              <tr key={uid}>
                <th scope="row">uid {uid}</th>
                <td>{what}</td>
                <td className={`${s.num} ${s.mono}`}>0%</td>
              </tr>
            ))}
          </tbody>
        </table>
        <p className={s.note}>
          Checked by <code>baseline</code> and <code>skills</code>.
        </p>
      </>
    ),
  },
];
