import { inflateSync } from "node:zlib";
import { describe, expect, it } from "vitest";
import Image, { size } from "@/app/opengraph-image";

/** Decode an 8-bit RGB or RGBA PNG, the only kinds next/og writes. */
function decodePng(png: Buffer) {
  const width = png.readUInt32BE(16);
  const height = png.readUInt32BE(20);
  const channels = png[25] === 6 ? 4 : 3;
  const idat: Buffer[] = [];
  for (let p = 8; p < png.length; p += png.readUInt32BE(p) + 12) {
    if (png.toString("latin1", p + 4, p + 8) === "IDAT") idat.push(png.subarray(p + 8, p + 8 + png.readUInt32BE(p)));
  }
  const raw = inflateSync(Buffer.concat(idat));
  const stride = width * channels;
  const out = Buffer.alloc(stride * height);
  for (let y = 0; y < height; y++) {
    const filter = raw[y * (stride + 1)]!;
    for (let i = 0; i < stride; i++) {
      const left = i >= channels ? out[y * stride + i - channels]! : 0;
      const up = y > 0 ? out[(y - 1) * stride + i]! : 0;
      const corner = y > 0 && i >= channels ? out[(y - 1) * stride + i - channels]! : 0;
      const est = left + up - corner;
      const [dl, du, dc] = [Math.abs(est - left), Math.abs(est - up), Math.abs(est - corner)];
      const paeth = dl <= du && dl <= dc ? left : du <= dc ? up : corner;
      const add = [0, left, up, (left + up) >> 1, paeth][filter]!;
      out[y * stride + i] = raw[y * (stride + 1) + 1 + i]! + add;
    }
  }
  const at = (x: number, y: number) => [...out.subarray(y * stride + x * channels, y * stride + x * channels + 3)];
  return { width, height, at };
}

describe("the Open Graph image (the card X, Discord and Telegram show for a link)", () => {
  it("keeps the MATCH stamp whole: nothing is drawn in the right margin", async () => {
    const res = await Image();
    const { width, height, at } = decodePng(Buffer.from(await res.arrayBuffer()));
    expect({ width, height }).toEqual(size);
    let ink = 0;
    let stampLeft = width;
    let stampRight = 0;
    for (let y = 0; y < height; y++) {
      for (let x = 0; x < width; x++) {
        const [r, g, b] = at(x, y) as [number, number, number];
        if (x >= width - 70 && r + g + b < 550) ink++;
        // the tangerine stamp sits in the lower right; the logo's bar is in the upper left
        if (y > height / 2 && r > 240 && g > 90 && g < 125 && b < 70) {
          stampLeft = Math.min(stampLeft, x);
          stampRight = Math.max(stampRight, x);
        }
      }
    }
    expect(ink).toBe(0);
    // wide enough for the word at 44 px plus its padding; it was 85 px when the caption squeezed it
    expect(stampRight - stampLeft).toBeGreaterThan(180);
  });
});
