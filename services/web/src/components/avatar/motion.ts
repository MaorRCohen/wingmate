// The motion of the 3D animals as plain numbers, so the rules can be tested without WebGL. The stage
// (animalStage.ts) turns these into the rig; the touch and keys (AnimalAvatar.tsx) feed them.

import type { AnimalId } from "@/api/types";

/** A drag turns the animal this many radians per pixel moved. */
export const DRAG_RADIANS_PER_PX = 0.012;
/** A pointer movement shorter than this (in pixels) is a tap, which hops. */
export const TAP_MAX_PX = 6;
/** One arrow key turns the animal this many radians. */
export const ARROW_STEP = 0.25;
/** The hop lasts this long, in milliseconds. */
export const HOP_MS = 550;

const REST_YAW = -0.97;
const LIONESS_REST_YAW = 0.6;
const HALF_FOV = (15 * Math.PI) / 180;

export type Spin = { yaw: number; pitch: number };

/** What the avatar is doing: listening (breathes), thinking (turns), calm (stands), still (poster only). */
export type AvatarMode = "listening" | "thinking" | "calm" | "still";
/** The modes that run the 3D stage. A still avatar is a poster, with no stage at all. */
export type StageMode = Exclude<AvatarMode, "still">;

/** The yaw the animal stands at when nothing moves it: it faces the user. */
export function restYaw(animal: AnimalId): number {
  return animal === "lioness" ? LIONESS_REST_YAW : REST_YAW;
}

/** The turn a drag of (dx, dy) pixels gives: horizontal turns around Y, vertical around X. */
export function dragSpin(dx: number, dy: number): Spin {
  return { yaw: dx * DRAG_RADIANS_PER_PX, pitch: dy * DRAG_RADIANS_PER_PX };
}

export function isTap(travelPx: number): boolean {
  return travelPx < TAP_MAX_PX;
}

/** The turn one arrow key gives, or null for any other key. */
export function arrowSpin(key: string): Spin | null {
  switch (key) {
    case "ArrowLeft":
      return { yaw: -ARROW_STEP, pitch: 0 };
    case "ArrowRight":
      return { yaw: ARROW_STEP, pitch: 0 };
    case "ArrowUp":
      return { yaw: 0, pitch: -ARROW_STEP };
    case "ArrowDown":
      return { yaw: 0, pitch: ARROW_STEP };
    default:
      return null;
  }
}

/**
 * The hop as CSS keyframes for the element that holds the animal: a small squash on take-off, a rise
 * of `height` pixels, and a landing where it started. The hop stays inside the avatar's circle.
 */
export function hopKeyframes(height: number): Keyframe[] {
  return [
    { offset: 0, transform: "translateY(0px) scale(1, 1)", easing: "ease-out" },
    { offset: 0.06, transform: "translateY(0px) scale(1.08, 0.92)", easing: "ease-in" },
    { offset: 0.12, transform: "translateY(0px) scale(1, 1)", easing: "ease-out" },
    { offset: 0.5, transform: `translateY(${-height}px) scale(1, 1)`, easing: "ease-in-out" },
    { offset: 1, transform: "translateY(0px) scale(1, 1)" },
  ];
}

/** Listening: the gentle breath, a scale of the height within 1.5% of 1. */
export function breathScale(seconds: number): number {
  return 1 + Math.sin(seconds * 1.6) * 0.015;
}

/** Thinking: a slow turn from side to side, half a radian at most. */
export function thinkingTurn(seconds: number): number {
  return Math.sin(seconds * 0.9) * 0.5;
}

/** The camera distance that fits a model of this bounding radius in the frame. */
export function fitDistance(radius: number): number {
  return (radius / Math.sin(HALF_FOV)) * 0.95;
}
