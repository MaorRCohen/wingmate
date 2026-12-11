import { describe, expect, it } from "vitest";

import {
  ARROW_STEP,
  DRAG_RADIANS_PER_PX,
  PITCH_LIMIT,
  TAP_MAX_PX,
  arrowSpin,
  breathScale,
  clampPitch,
  coastAfter,
  coastStart,
  dragSpin,
  easeWeight,
  fitDistance,
  hopKeyframes,
  isTap,
  restYaw,
  thinkingTurn,
} from "./motion";

describe("the rest pose", () => {
  it("turns every animal to face the user, lioness less", () => {
    expect(restYaw("lion")).toBe(-0.97);
    expect(restYaw("dolphin")).toBe(-0.97);
    expect(restYaw("lioness")).toBe(0.6);
  });
});

describe("a drag", () => {
  it("turns across the screen by the pixels moved, in both directions", () => {
    expect(dragSpin(100, 0)).toEqual({ yaw: 100 * DRAG_RADIANS_PER_PX, pitch: 0 });
    expect(dragSpin(0, -50)).toEqual({ yaw: 0, pitch: -50 * DRAG_RADIANS_PER_PX });
  });

  it("counts a movement under the tap limit as a tap", () => {
    expect(isTap(TAP_MAX_PX - 1)).toBe(true);
    expect(isTap(TAP_MAX_PX)).toBe(false);
  });

  it("turns the animal with the arrow keys and ignores other keys", () => {
    expect(arrowSpin("ArrowLeft")).toEqual({ yaw: -ARROW_STEP, pitch: 0 });
    expect(arrowSpin("ArrowRight")).toEqual({ yaw: ARROW_STEP, pitch: 0 });
    expect(arrowSpin("ArrowUp")).toEqual({ yaw: 0, pitch: -ARROW_STEP });
    expect(arrowSpin("ArrowDown")).toEqual({ yaw: 0, pitch: ARROW_STEP });
    expect(arrowSpin("Enter")).toBeNull();
  });
});

describe("the hop", () => {
  it("rises by the given height, squashes at take-off and lands where it started", () => {
    const frames = hopKeyframes(12);

    expect(frames[0]).toEqual(expect.objectContaining({ transform: "translateY(0px) scale(1, 1)" }));
    expect(frames.some((frame) => frame.transform === "translateY(-12px) scale(1, 1)")).toBe(true);
    expect(frames.some((frame) => frame.transform === "translateY(0px) scale(1.08, 0.92)")).toBe(true);
    expect(frames.at(-1)).toEqual(expect.objectContaining({ transform: "translateY(0px) scale(1, 1)" }));
  });
});

describe("the idle motion", () => {
  it("breathes within 1.5% of its size and starts at rest", () => {
    expect(breathScale(0)).toBe(1);
    for (let t = 0; t < 10; t += 0.1) {
      expect(Math.abs(breathScale(t) - 1)).toBeLessThanOrEqual(0.015 + 1e-9);
    }
  });

  it("turns side to side in the thinking mode, never more than half a radian", () => {
    let widest = 0;
    for (let t = 0; t < 20; t += 0.05) widest = Math.max(widest, Math.abs(thinkingTurn(t)));

    expect(widest).toBeGreaterThan(0.4);
    expect(widest).toBeLessThanOrEqual(0.5 + 1e-9);
  });
});

describe("where the animal stays", () => {
  it("keeps the tilt within the gentle range, and lets a smaller tilt through", () => {
    expect(clampPitch(PITCH_LIMIT + 1)).toBe(PITCH_LIMIT);
    expect(clampPitch(-PITCH_LIMIT - 1)).toBe(-PITCH_LIMIT);
    expect(clampPitch(0.2)).toBe(0.2);
  });

  it("coasts a moment in the direction of the drag, slowing down, then stops", () => {
    const speed = { yaw: 0.1, pitch: -0.05 };

    const soon = coastAfter(speed, 0.1);
    expect(soon.yaw).toBeGreaterThan(0);
    expect(soon.yaw).toBeLessThan(speed.yaw);
    expect(soon.pitch).toBeLessThan(0);
    expect(coastAfter(speed, 0)).toEqual(speed);
    expect(coastAfter(speed, 10)).toEqual({ yaw: 0, pitch: 0 });
  });

  it("does not coast at all under reduced motion", () => {
    expect(coastStart({ yaw: 0.1, pitch: 0.2 }, true)).toEqual({ yaw: 0, pitch: 0 });
    expect(coastStart({ yaw: 0.1, pitch: 0.2 }, false)).toEqual({ yaw: 0.1, pitch: 0.2 });
  });

  it("fades the thinking turn in and out without overshooting, and lands on the target", () => {
    let weight = 0;
    for (let frame = 0; frame < 120; frame += 1) {
      weight = easeWeight(weight, 1, 1 / 60);
      expect(weight).toBeLessThanOrEqual(1);
    }
    expect(weight).toBe(1);

    for (let frame = 0; frame < 180; frame += 1) {
      weight = easeWeight(weight, 0, 1 / 60);
      expect(weight).toBeGreaterThanOrEqual(0);
    }
    expect(weight).toBe(0);
  });
});

describe("the camera", () => {
  it("stands farther back for a bigger model, so the whole animal fits", () => {
    expect(fitDistance(1)).toBeGreaterThan(fitDistance(0.5));
    expect(fitDistance(1)).toBeCloseTo((1 / Math.sin((15 * Math.PI) / 180)) * 0.95, 6);
  });
});
