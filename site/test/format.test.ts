import { expect, it } from "vitest";
import { ageOf, formatUtc, shortKey, STALE_MS } from "@/lib/format";

it("formats a fetch time in UTC with no locale", () => {
  expect(formatUtc("2026-12-11T10:04:59.900Z")).toBe("2026-12-11 10:04 UTC");
});

it("calls data stale after 10 minutes, not before", () => {
  const at = "2026-12-11T10:00:00Z";
  const t = Date.parse(at);
  expect(ageOf(at, t + 30_000)).toEqual({ text: "less than a minute ago", stale: false });
  expect(ageOf(at, t + STALE_MS)).toEqual({ text: "10 min ago", stale: false });
  expect(ageOf(at, t + STALE_MS + 1000)).toEqual({ text: "10 min ago", stale: true });
  expect(ageOf("garbage", t).stale).toBe(true);
});

it("shortens a hotkey to its ends", () => {
  expect(shortKey("5H3sCUWoFUdQK8TXZpMh8CTTyUXJaPhb4N1adKvrt9X18zFD")).toBe("5H3sCU…X18zFD");
});
