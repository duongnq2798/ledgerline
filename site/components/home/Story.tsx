import type { ReactNode } from "react";
import Link from "next/link";
import { CopyButton } from "@/components/CopyButton";
import { pct } from "@/lib/board";
import { exhibit as x, FIELD_LABEL, type Reader, type Value } from "@/lib/exhibit";
import { verifyCommand } from "@/lib/judge";
import { loop, underline } from "@/lib/pencil";
import { countWord, diffParts, listed } from "@/lib/words";
import s from "./Story.module.css";
import { StoryBeats } from "./StoryBeats";

const ID = "one-page";
/** An amount as the page prints it, from hundredths. */
const cents = (v: unknown) => (Number(v) / 100).toLocaleString("en-US", { minimumFractionDigits: 2 });
const mark = (field: string) => x.marks.find((m) => m.field === field)!;

/** Which beats each pencil mark is on the page for. The two tax IDs sit between tight lines, so a
 * line goes under them instead of a loop through their neighbours. */
const MARKS: [field: string, beats: string, draw: typeof loop][] = [
  ["invoice_number", "0 3 5", loop],
  ["seller.tax_id", "3 5", underline],
  ["issue_date", "3 5", loop],
  ["buyer.tax_id", "3 5", underline],
  ["line_items.21.quantity", "4 5", loop],
  ["line_items.21.amount", "4 5", loop],
];

const whose = (r: Reader) => (r.role === null ? "not ours" : "ours");

/** One answer against the truth: the characters that differ are marked, and said in words. */
function Answer({ truth, read }: { truth: Value; read: Value }) {
  if (read === null) return <span className={s.none}>no answer</span>;
  const [a, b] = [String(truth), String(read)];
  if (a === b) return <span>{b}</span>;
  const d = diffParts(a, b);
  return (
    <span className={s.wrong}>
      {d.pre}
      <mark>{d.b || "\u00a0"}</mark>
      {d.post}
      <span className="visually-hidden"> (wrong)</span>
    </span>
  );
}

function Verdict({ ok }: { ok: boolean }) {
  return (
    <svg className={s.verdict} data-ok={ok} viewBox="0 0 16 16" aria-hidden="true">
      <path d={ok ? "M2.5 8.6c1.3 1 2.4 2.5 3.2 4.3C7.4 8.6 9.9 5.3 13.6 2.6" : "M3.2 3.4c3.1 2.8 6.1 5.9 9.5 9.4M12.4 3.1C9.2 6.1 6.3 9.300 3.5 12.9"} />
    </svg>
  );
}

const readers = [x.best, x.vlm, x.vlmB];
const HEADER = ["invoice_number", "seller.tax_id", "issue_date", "buyer.tax_id"];

/** The page as the seed draws it, with the pencil marks on it. `header` leaves out the marks of row
 * 21, for a picture that stops above it. */
export function Sheet({ first = false, header = false, children }: { first?: boolean; header?: boolean; children?: ReactNode }) {
  return (
    <div className={s.sheet}>
      <div className={s.shadow} />
      {/* eslint-disable-next-line @next/next/no-img-element */}
      <img
        className={s.page}
        src={x.image}
        width={x.width}
        height={x.height}
        fetchPriority={first ? "high" : undefined}
        loading={first ? undefined : "lazy"}
        decoding="async"
        alt={first ? `A ${x.rows}-row commercial invoice with folds, a shadow and a RECEIVED stamp: document ${x.page} of round ${x.round}` : ""}
      />
      <svg className={s.pencil} viewBox={`0 0 ${x.width} ${x.height}`} aria-hidden="true">
        {MARKS.filter(([field]) => !header || HEADER.includes(field)).map(([field, beats, draw]) => (
          <g key={field} data-on={beats}>
            <path pathLength={1} d={draw(mark(field).box, 0)} />
            <path pathLength={1} d={draw(mark(field).box, 1)} />
          </g>
        ))}
      </svg>
      {children}
    </div>
  );
}

/** It lands on the signature line, clear of the total. */
export function MatchStamp() {
  return (
    <p className={s.stamp} aria-hidden="true">
      <b>MATCH</b>
      <span>round {x.round}</span>
    </p>
  );
}

/** Three answers to this page against the truth, value by value. */
export function MarksTable() {
  return (
    <div className={s.scroll}>
      <table className={s.marks}>
        <caption className="visually-hidden">Three answers to this page against the truth</caption>
        <thead>
          <tr>
            <td />
            {readers.map((r) => (
              <th key={r.uid} scope="col">
                uid {r.uid}
                <small>{whose(r)}</small>
              </th>
            ))}
          </tr>
        </thead>
        <tbody>
          {HEADER.map((f) => (
            <tr key={f}>
              <th scope="row">{FIELD_LABEL[f]}</th>
              {readers.map((r) => (
                <td key={r.uid}>
                  <Answer truth={mark(f).truth} read={r.read[f] ?? null} />
                </td>
              ))}
            </tr>
          ))}
          <tr>
            <th scope="row">Values right</th>
            {readers.map((r) => (
              <td key={r.uid}>
                {r.right} of {x.values}
              </td>
            ))}
          </tr>
          <tr className={s.sum}>
            <th scope="row">Score</th>
            {readers.map((r) => (
              <td key={r.uid}>{r.score.toFixed(3)}</td>
            ))}
          </tr>
        </tbody>
      </table>
    </div>
  );
}

function Stage() {
  const inv = mark("invoice_number");
  return (
    <figure className={s.stage}>
      <div className={s.desk}>
        <Sheet first>
          <MatchStamp />
        </Sheet>
        <div className={s.slip}>
          <p>The ringed number, as three miners read it</p>
          <ul>
            {readers.map((r) => (
              <li key={r.uid}>
                <Verdict ok={r.read.invoice_number === inv.truth} />
                <code>
                  <Answer truth={inv.truth} read={r.read.invoice_number ?? null} />
                </code>
                <span>
                  miner {r.uid}, {whose(r)}
                </span>
              </li>
            ))}
          </ul>
        </div>
      </div>
      <figcaption>
        Round {x.round}, document {x.page} of {x.pages}, {x.tier === "hard" && "one of its hard ones, "}drawn again from the seed. Pixels can
        differ slightly from the miners&rsquo; copy.
      </figcaption>
    </figure>
  );
}

/** The home page's opening: one real page of one real round, followed from its seed to its stamp.
 * The page stays in view while the text scrolls beside it. Each beat says all it has to say in
 * text; the camera and the pencil only point. Without JavaScript, or with reduced motion, the page
 * lies still with every mark on it. */
export function Story({ hero }: { hero: ReactNode }) {
  const qty = mark("line_items.21.quantity");
  const amount = mark("line_items.21.amount");
  const last = x.pay.at(-1)!;
  return (
    <section id={ID} className={s.story} data-step="0" aria-labelledby="h-hero">
      <div className={s.hero} data-beat="0">
        {hero}
      </div>
      <Stage />
      <ol className={s.beats}>
        <li className={s.beat} data-beat="1">
          <h2>Made from a seed nobody could pick</h2>
          <p>
            The validator draws every page from a seed, so it knows each of this invoice&rsquo;s {x.values} values before anyone reads
            it. The seed mixes two numbers: one the validator had locked in on chain, by its hash, and a drand pulse that did not exist yet.
          </p>
          <dl className={s.seed}>
            <div>
              <dt>Committed on chain</dt>
              <dd>{x.chainAnchor.slice(0, 16)}…</dd>
            </div>
            <div>
              <dt>
                Revealed this round <small>hashed {x.round.toLocaleString("en-US")} times, it is the one above</small>
              </dt>
              <dd>{x.chainValue.slice(0, 16)}…</dd>
            </div>
            <div>
              <dt>drand pulse {x.drandRound.toLocaleString("en-US")}</dt>
              <dd>{x.drandRandomness.slice(0, 16)}…</dd>
            </div>
            <div className={s.sum}>
              <dt>Seed of round {x.round}</dt>
              <dd>{x.seed.slice(0, 16)}…</dd>
            </div>
          </dl>
        </li>
        <li className={s.beat} data-beat="2">
          <h2>Sent to every miner at once</h2>
          <p>
            All {x.miners} miners get the same picture, sideways and creased, and have {x.timeoutS} seconds to turn it into JSON. Any model
            may do the reading.
          </p>
          <dl className={s.times}>
            {readers.map((r) => (
              <div key={r.uid}>
                <dt>
                  uid {r.uid}, {whose(r)}
                </dt>
                <dd>
                  <i style={{ "--part": r.latencyS / x.timeoutS } as React.CSSProperties} aria-hidden="true" />
                  <span>{r.latencyS.toFixed(1)} s</span>
                </dd>
              </div>
            ))}
          </dl>
        </li>
        <li className={s.beat} data-beat="3">
          <h2>Marked against the exact truth</h2>
          <p>
            No person and no model grades the answers. In the header a right value earns 1, a blank 0, and a wrong number loses 1,
            or 3 when a payment depends on it. The header is 65% of the score.
          </p>
          <MarksTable />
        </li>
        <li className={s.beat} data-beat="4">
          <h2>Copies share one pay</h2>
          <p>
            Two values are ringed in one row: {String(qty.truth)} pieces and {cents(amount.truth)}. Uids {listed(x.copies)} all answered{" "}
            {String(x.vlm.read["line_items.21.quantity"])} and {cents(x.vlm.read["line_items.21.amount"])}, and share the same {x.sharedMistakes} mistakes on this page. Uid 11 is our miner and the other {countWord(x.copies.length - 1)} are test copies of it: the validator links them and pays the
            {" "}{countWord(x.copies.length)} as one.
          </p>
          <figure className={s.pay}>
            <figcaption>
              Weight the validator set on chain. It follows skill averaged over many rounds, not one page, and 40% goes to the current
              leader. uid {x.best.uid}, not ours, was first scored in round {x.round}.
            </figcaption>
            <ul className={s.key} aria-hidden="true">
              <li data-who="best">uid {x.best.uid}</li>
              <li data-who="b">uid {x.vlmB.uid}</li>
              <li data-who="copies">the {countWord(x.copies.length)}, together</li>
            </ul>
            {x.pay.map((p) => (
              <div key={p.round} className={s.payRow}>
                <span>Round {p.round}</span>
                <div aria-hidden="true">
                  {([["best", p.best], ["b", p.vlmB], ["copies", p.copies]] as const).map(
                    ([who, v]) =>
                      v > 0 && (
                        <i key={who} data-who={who} style={{ flexGrow: v }}>
                          {Math.round(v * 100)}%
                        </i>
                      ),
                  )}
                </div>
                <span className="visually-hidden">
                  uid {x.best.uid} {pct(p.best)}, uid {x.vlmB.uid} {pct(p.vlmB)}, the {countWord(x.copies.length)} linked miners {pct(p.copies)} together
                </span>
              </div>
            ))}
          </figure>
          <p className={s.after}>
            Four rounds after it arrived, the better reader held {Math.round(last.best * 100)}% of the weight.
          </p>
        </li>
        <li className={s.beat} data-beat="5">
          <h2>Recomputed by anyone</h2>
          <p>
            The log of round {x.round} is public: the seed, every signed answer, every score. One command rebuilds every answer
            key from the seed and does the math again, with no wallet and nothing to clone.
          </p>
          <div className={s.command}>
            <code>{verifyCommand(x.round)}</code>
            <CopyButton text={verifyCommand(x.round)} label={`the command that recomputes round ${x.round}`} />
          </div>
          <p className={s.after}>
            The validator&rsquo;s own check of this round, chain included: {x.check.ok} ok, {x.check.skip} skipped, {x.check.fail} failed.{" "}
            <Link href={`/rounds/${x.round}`}>Open round {x.round}</Link>
          </p>
        </li>
      </ol>
      <StoryBeats story={ID} />
    </section>
  );
}
