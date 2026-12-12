import { describe, expect, it } from "vitest";
import recorded from "@/content/recorded-call.json";

// The answer the public gateway gave on 2026-12-11 17:42 UTC to POST /v1/extract?schema_id=receipt.v1
// for a generated receipt; kept verbatim, never edited for show.
describe("recorded call", () => {
  it("is the gateway's answer, served by uid 11 in 0.011 s (a memory hit, which the page says)", () => {
    expect(recorded.schema_id).toBe("receipt.v1");
    expect(recorded.served_by.uid).toBe(11);
    expect(recorded.served_by.latency_s).toBe(0.011);
    expect(recorded.upload.sha256).toMatch(/^[0-9a-f]{64}$/);
    expect(Object.keys(recorded)).toEqual(["schema_id", "result", "confidence", "served_by", "accuracy", "upload", "notice"]);
  });
});
