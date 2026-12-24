import type { ReactNode } from "react";
import s from "./Glossary.module.css";

export const TERMS = {
  u16: {
    name: "u16",
    meaning: "Weights are sent as 16-bit integers (0 to 65535); shown here as a share of emission.",
  },
  tempo: {
    name: "tempo",
    meaning: "A run of 360 blocks on this subnet. The validator waits at least one between two weight settings, which makes it every third round.",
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
  "commit-reveal": {
    name: "commit-reveal",
    meaning:
      "The validator sends its weights to the chain hidden (the commit); the chain makes them readable two tempos later (the reveal), so no one can copy them in between. A round's log is published after the reveal.",
  },
  LLR: {
    name: "LLR link",
    meaning:
      "Two miners are linked when their shared rare mistakes are at least 1,000 times likelier from copying than by chance, with at least 10 such mistakes in the last 50 rounds. LLR is the log-likelihood ratio that measures this; the threshold is τ = ln 1000.",
  },
  hotkey: {
    name: "hotkey",
    meaning: "The key a miner signs its answers with. Each registered hotkey holds a uid on the subnet.",
  },
  coldkey: {
    name: "coldkey",
    meaning: "The wallet key that owns hotkeys. Hotkeys on one coldkey are paid as one miner.",
  },
  uid: {
    name: "uid",
    meaning: "A hotkey's slot number on the subnet: miner 11 is the hotkey in slot 11.",
  },
  "floor miner": {
    name: "floor miner",
    meaning:
      "One of our demo miners whose answers are no better than the validator's own OCR baseline (baseline, random, prior and oversize answers), so its skill is 0.",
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

/** The terms in full, for touch and keyboard readers. `keys` limits and orders the list;
 * `summary` names where the terms are used. */
export function Glossary({ keys = Object.keys(TERMS) as TermKey[], summary = "Terms on this page" }: { keys?: TermKey[]; summary?: string }) {
  return (
    <details className={s.terms}>
      <summary>{summary}</summary>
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
