import { describe, expect, it } from "vitest";

import {
  ARROW_STEP,
  DRAG_RADIANS_PER_PX,
  TAP_MAX_PX,
  arrowSpin,
  breathScale,
  dragSpin,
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

describe("the camera", () => {
  it("stands farther back for a bigger model, so the whole animal fits", () => {
    expect(fitDistance(1)).toBeGreaterThan(fitDistance(0.5));
    expect(fitDistance(1)).toBeCloseTo((1 / Math.sin((15 * Math.PI) / 180)) * 0.95, 6);
  });
});
