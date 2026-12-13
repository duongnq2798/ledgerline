import type { ReactNode } from "react";
import s from "./Glossary.module.css";

export const TERMS = {
  u16: {
    name: "u16",
    meaning: "Weights are sent as 16-bit integers (0 to 65535); shown here as a share of emission.",
  },
  tempo: {
    name: "tempo",
    meaning: "A run of 360 blocks on this subnet. The validator sends weights once per tempo, by commit-reveal.",
  },
  EMA: {
    name: "EMA",
    meaning: "Exponential moving average: a running average in which recent rounds count more than old ones.",
  },
  "winner pool": {
    name: "winner pool",
    meaning: "40% of the emission goes to the top cluster; the other 60% is split across all clusters, the top one included, in proportion to skill cubed.",
  },
  drand: {
    name: "drand",
    meaning:
      "A public randomness beacon. Each round's seed mixes the next value of the validator's hash chain, whose anchor s_0 is committed on chain, with a drand pulse the chain stores separately. The validator knows its hash chain in advance, so the drand pulse is what makes each round's seed unpredictable to miners.",
  },
} as const;

export type TermKey = keyof typeof TERMS;

/** An inline defined term: <dfn> with the meaning in a title, repeated in `Glossary`. */
export function Term({ k, children }: { k: TermKey; children?: ReactNode }) {
  const t = TERMS[k];
  return (
    <dfn className={s.term} title={t.meaning}>
      {children ?? t.name}
    </dfn>
  );
}

/** The terms in full, for touch and keyboard readers. `keys` limits and orders the list. */
export function Glossary({ keys = Object.keys(TERMS) as TermKey[] }: { keys?: TermKey[] }) {
  return (
    <details className={s.terms}>
      <summary>Terms on this page</summary>
      <dl className={s.list}>
        {keys.map((k) => (
          <div key={k}>
            <dt>{TERMS[k].name}</dt>
            <dd>{TERMS[k].meaning}</dd>
          </div>
        ))}
      </dl>
    </details>
  );
}
