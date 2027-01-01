import type { Who } from "@/lib/desk";

/** Categorical slots on the desk's dark card (#1B1815), checked with the palette validator: all
 * six pass contrast, colour-vision separation and the lightness band. A miner keeps its colour in
 * every panel; copies wear their original's. */
const OURS = { "VLM-b": "#2AA876", VLM: "#3D9BE0" } as const;
const OUTSIDE = ["#B58900", "#C46BD6", "#FC6B33", "#8C7CF0"];
export const QUIET = "#7D756D";

/** hotkey -> colour. Outside miners take the last four slots in the order given (those in the record
 * first, so a newcomer never repaints them); later ones go quiet. */
export function colours(who: readonly Who[]): Map<string, string> {
  const outside = who.filter((w) => w.kind === "outside");
  return new Map(
    who.map((w) => [
      w.hotkey,
      w.kind === "outside"
        ? (OUTSIDE[outside.indexOf(w)] ?? QUIET)
        : w.kind === "copy"
          ? OURS.VLM
          : ((OURS as Record<string, string>)[w.name] ?? QUIET),
    ]),
  );
}
