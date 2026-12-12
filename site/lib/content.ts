/** Committed JSON written by scripts/site_specimen.py from published round logs. Parsed at module
 * load: a missing or malformed file throws, so the build fails instead of rendering an empty receipt. */
import rawRoles from "@/content/roles.json";
import rawShareStory from "@/content/share-story.json";
import rawSpecimen from "@/content/specimen.json";
import { SS58, type Parsed } from "@/lib/parse";

export interface SpecimenField { name: string; miner: string | null; truth: string | null; score: number; }
export interface Specimen {
  round: number; docIndex: number; docCount: number; docId: string; schemaId: string; truthSha256: string;
  image: string; imageWidth: number; imageHeight: number; imageMatchesLog: boolean;
  miner: { uid: number; hotkey: string; role: string };
  docScore: number; fields: SpecimenField[];
  flow: { seedPrefix: string; drandRound: number; miners: number; logSha256Prefix: string };
  generatedAt: string; command: string;
}
export interface ShareSide {
  round: number; operatorShare: number; vlmBShare: number; noisyLinked: boolean;
  rows: { hotkey: string; role: string; share: number; cluster: number | null }[];
}
export interface ShareStory { before: ShareSide; after: ShareSide; command: string; }

type Obj = Record<string, unknown>;
const isObj = (x: unknown): x is Obj => typeof x === "object" && x !== null && !Array.isArray(x);
const isNum = (x: unknown): x is number => typeof x === "number" && Number.isFinite(x);
const intIn = (x: unknown, lo: number, hi: number): x is number =>
  typeof x === "number" && Number.isSafeInteger(x) && x >= lo && x <= hi;
const unit = (x: unknown): x is number => isNum(x) && x >= 0 && x <= 1;
const str = (x: unknown, max = 512): x is string => typeof x === "string" && x.length <= max;
const strOrNull = (x: unknown): x is string | null => x === null || str(x, 2000);
const HEX64 = /^[0-9a-f]{64}$/;
const IMAGE = /^\/specimen\/[A-Za-z0-9._-]+\.(webp|png|jpg)$/;
const MAX_FIELDS = 200;
const MAX_ROWS = 64;

export function parseSpecimen(x: unknown): Parsed<Specimen> {
  const bad = (what: string): Parsed<Specimen> => ({ ok: false, reason: `specimen: ${what}` });
  if (!isObj(x)) return bad("not an object");
  const { round, doc_index, doc_count, doc_id, schema_id, truth_sha256, image, image_width, image_height } = x;
  if (!intIn(round, 0, 1e9)) return bad("round");
  if (!intIn(doc_index, 0, 10_000) || !intIn(doc_count, 1, 10_000) || doc_index >= doc_count) return bad("doc index");
  if (!str(doc_id, 64) || !str(schema_id, 128)) return bad("doc_id or schema_id");
  if (!str(truth_sha256, 64) || !HEX64.test(truth_sha256)) return bad("truth_sha256");
  if (!str(image, 200) || !IMAGE.test(image)) return bad("image is not under /specimen/");
  if (!intIn(image_width, 1, 20_000) || !intIn(image_height, 1, 20_000)) return bad("image size");
  if (typeof x.image_matches_log !== "boolean") return bad("image_matches_log");
  const { miner, doc_score, fields, flow, generated_at, command } = x;
  if (!isObj(miner) || !intIn(miner.uid, 0, 65535) || !str(miner.hotkey, 48) || !SS58.test(miner.hotkey) || !str(miner.role, 64))
    return bad("miner");
  if (!unit(doc_score)) return bad("doc_score");
  if (!Array.isArray(fields) || fields.length === 0 || fields.length > MAX_FIELDS) return bad("fields");
  const outFields: SpecimenField[] = [];
  for (const f of fields) {
    if (!isObj(f) || !str(f.name, 128) || !strOrNull(f.miner) || !strOrNull(f.truth) || !unit(f.score))
      return bad("a field is malformed or its score is outside 0..1");
    outFields.push({ name: f.name, miner: f.miner, truth: f.truth, score: f.score });
  }
  if (!isObj(flow) || !str(flow.seed_prefix, 64) || !intIn(flow.drand_round, 0, 1e12) ||
      !intIn(flow.miners, 0, 1000) || !str(flow.log_sha256_prefix, 64)) return bad("flow");
  if (!str(generated_at, 64) || !str(command, 512)) return bad("generated_at or command");
  return {
    ok: true,
    data: {
      round, docIndex: doc_index, docCount: doc_count, docId: doc_id, schemaId: schema_id,
      truthSha256: truth_sha256, image, imageWidth: image_width, imageHeight: image_height,
      imageMatchesLog: x.image_matches_log, miner: { uid: miner.uid, hotkey: miner.hotkey, role: miner.role },
      docScore: doc_score, fields: outFields,
      flow: { seedPrefix: flow.seed_prefix, drandRound: flow.drand_round, miners: flow.miners, logSha256Prefix: flow.log_sha256_prefix },
      generatedAt: generated_at, command,
    },
  };
}

function side(x: unknown): ShareSide | null {
  if (!isObj(x) || !intIn(x.round, 0, 1e9) || !unit(x.operator_share) || !unit(x.vlm_b_share)) return null;
  if (typeof x.noisy_linked !== "boolean" || !Array.isArray(x.rows) || x.rows.length > MAX_ROWS) return null;
  const rows: ShareSide["rows"] = [];
  for (const r of x.rows) {
    if (!isObj(r) || !str(r.hotkey, 48) || !SS58.test(r.hotkey) || !str(r.role, 64) || !unit(r.share)) return null;
    if (!(r.cluster === null || intIn(r.cluster, 0, 1024))) return null;
    rows.push({ hotkey: r.hotkey, role: r.role, share: r.share, cluster: r.cluster });
  }
  return { round: x.round, operatorShare: x.operator_share, vlmBShare: x.vlm_b_share, noisyLinked: x.noisy_linked, rows };
}

export function parseShareStory(x: unknown): Parsed<ShareStory> {
  if (!isObj(x)) return { ok: false, reason: "share-story: not an object" };
  const before = side(x.before);
  const after = side(x.after);
  if (!before || !after) return { ok: false, reason: "share-story: a side is malformed or a share is outside 0..1" };
  if (!str(x.command, 512)) return { ok: false, reason: "share-story: command" };
  return { ok: true, data: { before, after, command: x.command } };
}

export function parseRoles(x: unknown): Parsed<Record<string, string>> {
  if (!isObj(x)) return { ok: false, reason: "roles: not an object" };
  const out: Record<string, string> = {};
  for (const [k, v] of Object.entries(x)) {
    if (!SS58.test(k)) return { ok: false, reason: "roles: a key is not a hotkey" };
    if (!str(v, 64)) return { ok: false, reason: "roles: a role is not a string" };
    out[k] = v;
  }
  return { ok: true, data: out };
}

function load<T>(name: string, p: Parsed<T>): T {
  if (!p.ok) throw new Error(`site/content/${name}.json: ${p.reason}`);
  return p.data;
}

export const specimen: Specimen = load("specimen", parseSpecimen(rawSpecimen));
export const shareStory: ShareStory = load("share-story", parseShareStory(rawShareStory));
export const roles: Record<string, string> = load("roles", parseRoles(rawRoles));
