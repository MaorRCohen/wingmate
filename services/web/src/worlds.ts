// The six worlds, in the order the settings show them. The colours are CSS (index.css); this list
// only gives each world its id and its name in the dictionary.

import type { WorldId } from "./api/types";
import type { Key } from "./i18n/he";

export const WORLDS: readonly { id: WorldId; nameKey: Key }[] = [
  { id: "aurora", nameKey: "worldAurora" },
  { id: "holographic", nameKey: "worldHolographic" },
  { id: "bioluminescent", nameKey: "worldBioluminescent" },
  { id: "pearl_pink", nameKey: "worldPearlPink" },
  { id: "lilac_nebula", nameKey: "worldLilacNebula" },
  { id: "sky_glass", nameKey: "worldSkyGlass" },
];

export const DEFAULT_WORLD: WorldId = "aurora";
