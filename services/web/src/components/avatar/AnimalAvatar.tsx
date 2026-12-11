// One animal: its halo in the world's colours, and the animal itself. Where WebGL works, the 3D stage
// draws the model (loaded on demand, so three.js stays out of the main bundle) and the poster shows
// until it is ready. Everywhere else, and while the model loads, the poster is the animal.
//
// The stage is a button named for the animal: a drag turns it, it coasts a moment and then stays
// where it was left; a tap, or Enter or Space, hops it in place; the arrow keys turn it, and it stays
// too. Its tilt stays within a gentle range (motion.ts). Reduced motion keeps the drag and the keys,
// and stops the coast, the breathing, the thinking turn and the hop.

import { useEffect, useRef, useState, type CSSProperties, type KeyboardEvent, type PointerEvent } from "react";

import { ANIMAL_TOUCH_KEY, modelSrc, posterSrc } from "@/avatars";
import type { AnimalId } from "@/api/types";
import { useT } from "@/i18n/form";
import { cn } from "@/lib/utils";

import type { StageHandle } from "./animalStage";
import { arrowSpin, dragSpin, HOP_MS, hopKeyframes, isTap, restYaw, type AvatarMode, type StageMode } from "./motion";
import { hasWebGL } from "./support";
import { useReducedMotion } from "./useReducedMotion";

/** The hop's height: a twelfth of the avatar's width, so it stays inside the circle. */
const HOP_SHARE = 0.12;

export function AnimalAvatar({
  animal,
  size,
  mode,
  className,
}: Readonly<{ animal: AnimalId; size?: number; mode: AvatarMode; className?: string }>) {
  const t = useT();
  const reduced = useReducedMotion();
  const [live, setLive] = useState(false);
  const figureRef = useRef<HTMLSpanElement>(null);
  const stageRef = useRef<StageHandle | null>(null);
  const grabbedAt = useRef<{ x: number; y: number } | null>(null);
  const travel = useRef(0);
  const showStage = mode !== "still";
  const style = size === undefined ? undefined : ({ "--orb-size": `${size}px` } as CSSProperties);

  // The mode and reduced motion reach a live stage at once; a stage that is still loading starts with them.
  const latest = useRef<{ mode: StageMode | null; reduced: boolean }>({ mode: null, reduced });
  useEffect(() => {
    if (mode === "still") return;
    latest.current = { mode, reduced };
    stageRef.current?.setMode(mode, reduced);
  }, [mode, reduced]);

  // One stage per animal on screen: it is made when the animal shows and disposed when it goes.
  useEffect(() => {
    const host = figureRef.current;
    if (!showStage || host === null || !hasWebGL()) return;
    let active = true;
    let made: StageHandle | null = null;
    const start = latest.current.mode ?? "listening";
    import("./animalStage")
      .then(({ mountStage }) =>
        mountStage(host, {
          model: modelSrc(animal),
          restYaw: restYaw(animal),
          mode: start,
          reduced: latest.current.reduced,
        }),
      )
      .then((stage) => {
        if (!active) {
          stage.dispose();
          return;
        }
        made = stage;
        stageRef.current = stage;
        setLive(true);
      })
      .catch(() => undefined); // the poster stays
    return () => {
      active = false;
      made?.dispose();
      stageRef.current = null;
      setLive(false);
    };
  }, [animal, showStage]);

  function grab(event: PointerEvent<HTMLButtonElement>) {
    event.currentTarget.setPointerCapture(event.pointerId);
    grabbedAt.current = { x: event.clientX, y: event.clientY };
    travel.current = 0;
    stageRef.current?.grab();
  }

  function move(event: PointerEvent<HTMLButtonElement>) {
    const from = grabbedAt.current;
    if (from === null) return;
    const dx = event.clientX - from.x;
    const dy = event.clientY - from.y;
    grabbedAt.current = { x: event.clientX, y: event.clientY };
    travel.current += Math.abs(dx) + Math.abs(dy);
    stageRef.current?.drag(dragSpin(dx, dy));
  }

  function letGo() {
    if (grabbedAt.current === null) return;
    grabbedAt.current = null;
    stageRef.current?.release();
  }

  /** A tap, or Enter or Space (which click the button), hops the animal. A drag does not. */
  function tap() {
    const tapped = isTap(travel.current);
    travel.current = 0;
    if (!tapped || reduced) return;
    const figure = figureRef.current;
    figure?.animate?.(hopKeyframes(figure.clientWidth * HOP_SHARE), { duration: HOP_MS });
  }

  function key(event: KeyboardEvent<HTMLButtonElement>) {
    const turn = arrowSpin(event.key);
    if (turn === null) return;
    event.preventDefault();
    stageRef.current?.nudge(turn);
  }

  const poster = live ? null : (
    <img className="avatar-animal__poster" src={posterSrc(animal)} alt="" draggable={false} />
  );
  const classes = cn("avatar-animal", mode === "calm" && "avatar-animal--calm", className);

  if (!showStage) {
    return (
      <div className={classes} style={style}>
        <span aria-hidden="true" className="avatar-animal__halo" />
        <span className="avatar-animal__figure">{poster}</span>
      </div>
    );
  }

  return (
    <div className={classes} style={style}>
      <span aria-hidden="true" className="avatar-animal__halo" />
      <button
        type="button"
        className="avatar-animal__stage"
        aria-label={t(ANIMAL_TOUCH_KEY[animal])}
        onPointerDown={grab}
        onPointerMove={move}
        onPointerUp={letGo}
        onPointerCancel={letGo}
        onClick={tap}
        onKeyDown={key}
      >
        <span className="avatar-animal__figure" ref={figureRef}>
          {poster}
        </span>
      </button>
    </div>
  );
}
