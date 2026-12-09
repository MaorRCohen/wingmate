// Where the trail's nodes sit. The nodes go down the page one after another and alternate between
// the right of the middle and the left. Each label sits on the outer side of its node, so the dotted
// path between the nodes never crosses text. Positions are in pixels of the trail's own box.

export const FALLBACK_WIDTH = 360;
const TOP = 60;
const BOTTOM = 60;
const STEP_WIDE = 120;
const STEP_NARROW = 128;
const GAP = 12;
const EDGE = 8;

export type Point = { x: number; y: number };

export type Placement = Point & {
  /** The label's left edge, relative to the node's own point. */
  labelLeft: number;
  labelWidth: number;
};

export type NodeSize = "now" | "week" | "milestone";

/** The dot's radius in pixels: the orb is the largest, then a week, then a milestone. */
export function radiusOf(size: NodeSize, compact: boolean): number {
  const diameter = {
    now: compact ? 62 : 80,
    week: compact ? 50 : 64,
    milestone: compact ? 40 : 48,
  }[size];
  return diameter / 2;
}

export function layoutTrail(
  radii: readonly number[],
  width: number,
  compact: boolean,
): { placements: Placement[]; height: number } {
  const box = width > 0 ? width : FALLBACK_WIDTH;
  const step = compact ? STEP_NARROW : STEP_WIDE;
  const placements = radii.map((radius, index): Placement => {
    const right = index % 2 === 0;
    const x = right ? box * 0.6 : box * 0.4;
    const y = TOP + index * step;
    if (right) {
      const offset = radius + GAP;
      return { x, y, labelLeft: offset, labelWidth: Math.max(box - x - offset - EDGE, 0) };
    }
    const offset = -(x - EDGE);
    return { x, y, labelLeft: offset, labelWidth: Math.max(x - EDGE - radius - GAP, 0) };
  });
  const height = radii.length === 0 ? 0 : TOP + (radii.length - 1) * step + BOTTOM;
  return { placements, height };
}

/** The dotted path through the points: each step is a smooth S-curve down to the next point. */
export function trailPath(points: readonly Point[]): string {
  const [first, ...rest] = points;
  if (first === undefined) return "";
  let path = `M${first.x} ${first.y}`;
  let previous = first;
  for (const point of rest) {
    const middle = (previous.y + point.y) / 2;
    path += ` C${previous.x} ${middle} ${point.x} ${middle} ${point.x} ${point.y}`;
    previous = point;
  }
  return path;
}
