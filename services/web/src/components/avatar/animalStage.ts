// The 3D stage of one animal: its model, two lights and a camera, drawn on a canvas inside the host.
// Only AnimalAvatar loads this module, and only when an animal shows with WebGL, so three.js stays
// out of the main bundle. The motion rules are in motion.ts; this file only turns them into a rig.

import * as THREE from "three";
import { GLTFLoader } from "three/examples/jsm/loaders/GLTFLoader.js";
import { MeshoptDecoder } from "three/examples/jsm/libs/meshopt_decoder.module.js";

import {
  breathScale,
  clampPitch,
  coastAfter,
  coastStart,
  easeWeight,
  fitDistance,
  thinkingTurn,
  type Spin,
  type StageMode,
} from "./motion";

export type StageOptions = { model: string; restYaw: number; mode: StageMode; reduced: boolean };

export type StageHandle = {
  setMode(mode: StageMode, reduced: boolean): void;
  /** The pointer is down: the animal follows it, and no coast runs. */
  grab(): void;
  /** One step of a drag: turns the animal, and keeps the step as the speed it coasts at. */
  drag(spin: Spin): void;
  /** The pointer is up: the animal coasts a moment, then stays where it was left (not when reduced). */
  release(): void;
  /** A turn without coasting (the arrow keys): the animal stays where it was left. */
  nudge(spin: Spin): void;
  dispose(): void;
};

const SUN_COLOUR = 0xffffff;
const SKY_COLOUR = 0xffffff;
const GROUND_COLOUR = 0x887766;
const MAX_STEP_SECONDS = 0.05;

/** Each model is read once; every stage on screen works on its own copy. */
const models = new Map<string, Promise<THREE.Group>>();

function loadModel(url: string): Promise<THREE.Group> {
  let model = models.get(url);
  if (model === undefined) {
    const loader = new GLTFLoader().setMeshoptDecoder(MeshoptDecoder);
    model = loader.loadAsync(url).then((gltf) => gltf.scene);
    models.set(url, model);
    // A model that fails to load is asked for again next time, not kept as a failure.
    model.catch(() => models.delete(url));
  }
  return model;
}

export async function mountStage(host: HTMLElement, options: StageOptions): Promise<StageHandle> {
  const source = await loadModel(options.model);
  return buildStage(host, source, options);
}

function buildStage(host: HTMLElement, source: THREE.Group, options: StageOptions): StageHandle {
  const renderer = new THREE.WebGLRenderer({ antialias: true, alpha: true });
  renderer.outputColorSpace = THREE.SRGBColorSpace;
  renderer.setPixelRatio(Math.min(window.devicePixelRatio, 2));
  host.append(renderer.domElement);

  const scene = new THREE.Scene();
  scene.add(new THREE.HemisphereLight(SKY_COLOUR, GROUND_COLOUR, 2.2));
  const sun = new THREE.DirectionalLight(SUN_COLOUR, 1.6);
  sun.position.set(2, 4, 5);
  scene.add(sun);

  // The animal is centred on the origin, and the camera stands far enough back to fit it.
  const animal = source.clone(true);
  const box = new THREE.Box3().setFromObject(animal);
  animal.position.sub(box.getCenter(new THREE.Vector3()));
  const distance = fitDistance(box.getSize(new THREE.Vector3()).length() / 2);
  const camera = new THREE.PerspectiveCamera(30, 1, distance / 100, distance * 100);
  camera.position.set(0, Math.sin(0.18) * distance, Math.cos(0.18) * distance);
  camera.lookAt(0, 0, 0);

  const pivot = new THREE.Group();
  pivot.add(animal);
  const breathing = new THREE.Group(); // scales the whole animal, for the breath
  breathing.add(pivot);
  scene.add(breathing);

  const rest = new THREE.Quaternion().setFromEuler(new THREE.Euler(0, options.restYaw, 0));
  const orient = new THREE.Quaternion(); // the person's turn: identity until they turn the animal
  const step = new THREE.Quaternion();
  const turn = new THREE.Quaternion();
  const axisX = new THREE.Vector3(1, 0, 0);
  const axisY = new THREE.Vector3(0, 1, 0);
  const timer = new THREE.Timer();

  let mode: StageMode = options.mode;
  let reduced = options.reduced;
  let dragging = false;
  /** The turn per 60th of a second that the animal still coasts at. */
  let velocity: Spin = { yaw: 0, pitch: 0 };
  /** The tilt so far, kept within the gentle range (see clampPitch). */
  let tilt = 0;
  /** How much of the thinking turn shows: it fades in and out, so the yaw left behind is kept. */
  let thinkWeight = 0;
  let elapsed = 0;
  let dirty = true;
  let frame = 0;

  /** Turns the animal by the spin, within the tilt range. Returns the part of the turn that happened. */
  function applySpin(spin: Spin): Spin {
    const tilted = clampPitch(tilt + spin.pitch);
    const pitch = tilted - tilt;
    tilt = tilted;
    step.setFromAxisAngle(axisY, spin.yaw);
    orient.premultiply(step);
    step.setFromAxisAngle(axisX, pitch);
    orient.premultiply(step);
    dirty = true;
    return { yaw: spin.yaw, pitch };
  }

  function tick(timestamp: number) {
    frame = requestAnimationFrame(tick);
    timer.update(timestamp);
    const dt = Math.min(timer.getDelta(), MAX_STEP_SECONDS);
    elapsed += dt;

    // The coast: the animal turns on at its speed, slowing down, and then it simply stays there.
    if (!dragging && (velocity.yaw !== 0 || velocity.pitch !== 0)) {
      applySpin({ yaw: velocity.yaw * dt * 60, pitch: velocity.pitch * dt * 60 });
      velocity = coastAfter(velocity, dt);
    }

    const thinking = mode === "thinking" && !reduced;
    const breathe = mode === "listening" && !reduced;
    thinkWeight = easeWeight(thinkWeight, thinking ? 1 : 0, dt);
    turn.setFromAxisAngle(axisY, thinkingTurn(elapsed) * thinkWeight);
    pivot.quaternion.copy(orient).multiply(turn).multiply(rest);
    breathing.scale.y = breathe ? breathScale(elapsed) : 1;

    if (dragging || thinking || breathe || thinkWeight !== 0 || dirty) {
      renderer.render(scene, camera);
      dirty = false;
    }
  }

  function resize() {
    const side = Math.max(1, Math.round(host.clientWidth));
    renderer.setSize(side, side, false);
    dirty = true;
  }
  const observer = typeof ResizeObserver === "function" ? new ResizeObserver(resize) : null;
  observer?.observe(host);
  resize();
  frame = requestAnimationFrame(tick);

  return {
    setMode(next, isReduced) {
      mode = next;
      reduced = isReduced;
      dirty = true;
    },
    grab() {
      dragging = true;
      velocity = { yaw: 0, pitch: 0 };
    },
    drag(spin) {
      // The coast starts at the speed of the last step that really turned the animal.
      velocity = applySpin(spin);
    },
    release() {
      dragging = false;
      velocity = coastStart(velocity, reduced);
    },
    nudge(spin) {
      applySpin(spin);
      velocity = { yaw: 0, pitch: 0 };
    },
    dispose() {
      cancelAnimationFrame(frame);
      observer?.disconnect();
      renderer.dispose();
      renderer.forceContextLoss();
      renderer.domElement.remove();
    },
  };
}
