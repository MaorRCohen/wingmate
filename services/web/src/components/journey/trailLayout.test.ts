import { describe, expect, it } from "vitest";

import { FALLBACK_WIDTH, layoutTrail, radiusOf, trailPath } from "./trailLayout";

describe("the trail's layout", () => {
  it("puts each node below the one before, alternating right and left of the middle", () => {
    const { placements } = layoutTrail([30, 20, 20, 20], 400, false);

    expect(placements.map((place) => place.x)).toEqual([240, 160, 240, 160]);
    expect(placements.map((place) => place.y)).toEqual([60, 180, 300, 420]);
  });

  it("puts each label on the outer side of its node, so the path never crosses text", () => {
    const [right, left] = layoutTrail([30, 30], 400, false).placements;

    // A right-hand node's label starts after the dot and runs to the edge of the box.
    expect(right?.labelLeft).toBe(30 + 12);
    expect(right?.labelWidth).toBe(400 - 240 - 30 - 12 - 8);
    // A left-hand node's label ends before the dot, and starts at the edge of the box.
    expect(left?.labelLeft).toBe(-(160 - 8));
    expect((left?.labelLeft ?? 0) + (left?.labelWidth ?? 0)).toBe(-(30 + 12));
  });

  it("uses the fallback width until the browser has measured the trail", () => {
    const { placements } = layoutTrail([30], 0, false);

    expect(placements[0]?.x).toBeCloseTo(FALLBACK_WIDTH * 0.6);
  });

  it("is as tall as its nodes and their steps, and empty with no nodes", () => {
    expect(layoutTrail([30, 30, 30], 400, false).height).toBe(60 + 2 * 120 + 60);
    expect(layoutTrail([30, 30, 30], 400, true).height).toBe(60 + 2 * 128 + 60);
    expect(layoutTrail([], 400, false).height).toBe(0);
  });

  it("makes the orb the largest dot, and a milestone the smallest", () => {
    expect(radiusOf("now", false)).toBeGreaterThan(radiusOf("week", false));
    expect(radiusOf("week", false)).toBeGreaterThan(radiusOf("milestone", false));
    expect(radiusOf("week", true)).toBeLessThan(radiusOf("week", false));
  });
});

describe("the dotted path", () => {
  it("starts at the first point and curves through each next one", () => {
    expect(trailPath([])).toBe("");
    expect(trailPath([{ x: 10, y: 20 }])).toBe("M10 20");
    expect(
      trailPath([
        { x: 10, y: 20 },
        { x: 30, y: 100 },
      ]),
    ).toBe("M10 20 C10 60 30 60 30 100");
  });
});
