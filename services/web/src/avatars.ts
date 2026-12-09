// The avatars in the order the settings show them: the orb first, then the eleven animals. The
// animals are 3D models in public/avatars/ (credits in public/avatars/CREDITS.md); each one has a
// poster that the settings tiles and the no-WebGL fallback show.

import type { AnimalId, AvatarId } from "./api/types";
import type { Key } from "./i18n/he";

export const AVATARS: readonly { id: AvatarId; nameKey: Key }[] = [
  { id: "orb", nameKey: "avatarOrb" },
  { id: "lion", nameKey: "avatarLion" },
  { id: "lioness", nameKey: "avatarLioness" },
  { id: "dolphin", nameKey: "avatarDolphin" },
  { id: "parrot", nameKey: "avatarParrot" },
  { id: "dog", nameKey: "avatarDog" },
  { id: "cat", nameKey: "avatarCat" },
  { id: "rabbit", nameKey: "avatarRabbit" },
  { id: "owl", nameKey: "avatarOwl" },
  { id: "turtle", nameKey: "avatarTurtle" },
  { id: "horse", nameKey: "avatarHorse" },
  { id: "penguin", nameKey: "avatarPenguin" },
];

/** The label of each animal's touch stage, with the Hebrew prefix already attached. */
export const ANIMAL_TOUCH_KEY: Record<AnimalId, Key> = {
  lion: "avatarTouchLion",
  lioness: "avatarTouchLioness",
  dolphin: "avatarTouchDolphin",
  parrot: "avatarTouchParrot",
  dog: "avatarTouchDog",
  cat: "avatarTouchCat",
  rabbit: "avatarTouchRabbit",
  owl: "avatarTouchOwl",
  turtle: "avatarTouchTurtle",
  horse: "avatarTouchHorse",
  penguin: "avatarTouchPenguin",
};

export const DEFAULT_AVATAR: AvatarId = "orb";

export function isAnimal(id: AvatarId): id is AnimalId {
  return id !== "orb";
}

export function posterSrc(animal: AnimalId): string {
  return `${import.meta.env.BASE_URL}avatars/posters/${animal}.webp`;
}

export function modelSrc(animal: AnimalId): string {
  return `${import.meta.env.BASE_URL}avatars/${animal}.glb`;
}
