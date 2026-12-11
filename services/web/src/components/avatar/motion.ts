// The motion of the 3D animals as plain numbers, so the rules can be tested without WebGL. The stage
// (animalStage.ts) turns these into the rig; the touch and keys (AnimalAvatar.tsx) feed them.
//
// Where the animal stays: a drag or an arrow key turns it, and it stays turned where the person left
// it. After a drag it coasts for a moment and stops there (never easing back to rest). The tilt is
// kept within PITCH_LIMIT, so it never turns over. Thinking turns it side to side around the yaw it
// is at, and the turn fades in and out, so the yaw left behind is the one it returns to.

import type { AnimalId } from "@/api/types";

/** A drag turns the animal this many radians per pixel moved. */
export const DRAG_RADIANS_PER_PX = 0.012;
/** A pointer movement shorter than this (in pixels) is a tap, which hops. */
export const TAP_MAX_PX = 6;
/** One arrow key turns the animal this many radians. */
export const ARROW_STEP = 0.25;
/** The hop lasts this long, in milliseconds. */
export const HOP_MS = 550;
/** The tilt up or down, in radians, either way: the animal never turns over. */
export const PITCH_LIMIT = 0.6;
/** A coast keeps this share of its speed for each 60th of a second. */
export const COAST_FRICTION = 0.9;
/** A coast slower than this (radians per 60th of a second) has stopped. */
export const COAST_STOP = 1e-6;
/** The thinking turn fades in and out at this rate per second. */
export const THINK_FADE_RATE = 4;
/** A fading weight this close to its target is the target. */
const WEIGHT_SNAP = 1e-3;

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

/** The tilt kept within PITCH_LIMIT either way. */
export function clampPitch(pitch: number): number {
  return Math.min(PITCH_LIMIT, Math.max(-PITCH_LIMIT, pitch));
}

/** The speed a drag leaves behind: it coasts, unless the person has asked for reduced motion. */
export function coastStart(speed: Spin, reduced: boolean): Spin {
  return reduced ? { yaw: 0, pitch: 0 } : speed;
}

/**
 * The coasting speed after `seconds`: it slows by COAST_FRICTION each 60th of a second, keeps its
 * direction, and is zero once it has stopped.
 */
export function coastAfter(speed: Spin, seconds: number): Spin {
  const decay = Math.pow(COAST_FRICTION, seconds * 60);
  const next = { yaw: speed.yaw * decay, pitch: speed.pitch * decay };
  return Math.abs(next.yaw) + Math.abs(next.pitch) < COAST_STOP ? { yaw: 0, pitch: 0 } : next;
}

/** Moves a weight (0 to 1) towards its target over `seconds`, without overshooting. */
export function easeWeight(weight: number, target: number, seconds: number): number {
  const next = weight + (target - weight) * Math.min(1, seconds * THINK_FADE_RATE);
  return Math.abs(target - next) < WEIGHT_SNAP ? target : next;
}

/** The camera distance that fits a model of this bounding radius in the frame. */
export function fitDistance(radius: number): number {
  return (radius / Math.sin(HALF_FOV)) * 0.95;
}
