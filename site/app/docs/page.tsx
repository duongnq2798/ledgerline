import type { Metadata } from "next";
import Link from "next/link";
import { DocsShell } from "@/components/DocsShell";
import { SiteFooter } from "@/components/SiteFooter";
import { SiteHeader } from "@/components/SiteHeader";
import { NETUID, REPO_URL, vpsUrl } from "@/lib/config";
import s from "./docs.module.css";

export const metadata: Metadata = {
  title: "Docs",
  description: "Run a miner on Ledgerline, see how scores and pay are computed, and recompute any round yourself.",
};

const VALIDATOR = "5G71dYGY4sZX6KLgt6sVgMA6pc6oyVMcaLBn8ypNUhf4fLrV";

const ROLES = [
  {
    href: "/docs/mining",
    want: "I want to mine",
    title: "Run a miner",
    text: "Copy one command. It installs the miner, connects your vision model, scores it with the real scorer, then asks before it registers.",
    note: "One command, on Linux, macOS or WSL2",
  },
  {
    href: "/docs/scoring",
    want: "I want to know how I am paid",
    title: "Scoring and pay",
    text: "Field scores, skill above the OCR baseline, clusters and the 40/60 split, with a live round worked through.",
    note: "Exact rules, real numbers",
  },
  {
    href: "/docs/verify",
    want: "I want to check the validator",
    title: "Recompute a round",
    text: "Download a published round and recompute its scores and weights. No wallet, no checkout; add --chain to check it against testnet.",
    note: "One command",
  },
  {
    href: "/docs/mechanism",
    want: "I am judging the subnet",
    title: "Attacks and limits",
    text: "Fifteen attacks, the code path that answers each, the live evidence and the test, then the limits that are still open.",
    note: "Two known gaps, stated",
  },
];

export default function DocsIndex() {
  return (
    <>
      <SiteHeader current="docs" />
      <main id="main">
        <DocsShell current="">
          <header className={s.head}>
            <p className={s.kicker}>Docs</p>
            <h1 className={s.title}>Start here</h1>
            <p className="lead">
              Ledgerline is a Bittensor subnet on testnet (netuid {NETUID}). Miners turn invoice and receipt images into
              JSON; the validator scores every answer against the exact truth it generated and publishes the logs, so
              anyone can recompute the scores.
            </p>
          </header>
          <ul className={s.roles}>
            {ROLES.map((r) => (
              <li key={r.href}>
                <Link className={s.role} href={r.href}>
                  <em>{r.want}</em>
                  <b>{r.title}</b>
                  <span>{r.text}</span>
                  <em>{r.note}</em>
                </Link>
              </li>
            ))}
          </ul>
          <section className={`${s.facts} ${s.prose}`} aria-labelledby="facts">
            <h2 id="facts">The subnet in one table</h2>
            <div className="table-scroll" role="region" aria-label="Subnet facts" tabIndex={0}>
              <table>
                <tbody>
                  <tr>
                    <th scope="row">Network</th>
                    <td>Bittensor testnet, netuid {NETUID}. Emissions are test TAO, which has no market value.</td>
                  </tr>
                  <tr>
                    <th scope="row">Task</th>
                    <td>
                      Image of an invoice or receipt in, JSON out. Schemas <code>vn_einvoice.v1</code>,{" "}
                      <code>commercial_invoice.v1</code>, <code>receipt.v2</code>.
                    </td>
                  </tr>
                  <tr>
                    <th scope="row">Round</th>
                    <td>Every 600 drand rounds (about 30 minutes). 8 generated documents, the same 8 for every miner.</td>
                  </tr>
                  <tr>
                    <th scope="row">Formula</th>
                    <td>
                      <code>v6-service-charge</code>, live since round 898 (<Link href="/docs/changelog">changelog</Link>).
                    </td>
                  </tr>
                  <tr>
                    <th scope="row">Validator</th>
                    <td>
                      One, run by the subnet owner: <code>{VALIDATOR}</code> (uid 0).
                    </td>
                  </tr>
                  <tr>
                    <th scope="row">Logs</th>
                    <td>
                      Published two tempos after each round at <a href={`${vpsUrl()}/rounds/`}>{vpsUrl()}/rounds/</a>,
                      mirrored by this site at <a href="/data/rounds/index.json">/data/rounds</a>.
                    </td>
                  </tr>
                  <tr>
                    <th scope="row">Code</th>
                    <td>
                      <a href={REPO_URL}>github.com/duongnq2798/ledgerline</a>, MIT. The validator and{" "}
                      <code>recompute</code> import the same scoring code.
                    </td>
                  </tr>
                </tbody>
              </table>
            </div>
            <h2 id="help">Help and safety</h2>
            <p>
              Ask in a <a href={`${REPO_URL}/issues`}>GitHub issue</a>, with your hotkey address and the round number. Nobody
              from Ledgerline will ever ask for your mnemonic, your coldkey file or your model API key: anyone who does is
              not us. The official addresses are on <Link href="/docs/security">Security</Link>.
            </p>
            <p>
              For agents: <a href="/llms.txt">/llms.txt</a> lists every page, and each page is served as Markdown at{" "}
              <code>/docs/&lt;page&gt;/md</code>.
            </p>
          </section>
        </DocsShell>
      </main>
      <SiteFooter />
    </>
  );
}
