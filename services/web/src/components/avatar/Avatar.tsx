// The persona's face: the orb (the CSS orb, unchanged) or one of the eleven animals in 3D. The
// animal is a live model where WebGL works, and its poster everywhere else (see AnimalAvatar).

import type { AvatarId } from "@/api/types";
import { Orb } from "@/components/Orb";
import { cn } from "@/lib/utils";

import { AnimalAvatar } from "./AnimalAvatar";
import type { AvatarMode } from "./motion";

/** The orb's own classes for the modes it has (the animal's are in AnimalAvatar). */
const ORB_MODE_CLASS: Partial<Record<AvatarMode, string>> = {
  thinking: "orb--thinking",
  calm: "orb--calm",
};

export function Avatar({
  kind,
  size,
  mode = "listening",
  className,
}: Readonly<{ kind: AvatarId; size?: number; mode?: AvatarMode; className?: string }>) {
  if (kind === "orb") {
    return <Orb size={size} className={cn(className, ORB_MODE_CLASS[mode])} />;
  }
  return <AnimalAvatar animal={kind} size={size} mode={mode} className={className} />;
}
