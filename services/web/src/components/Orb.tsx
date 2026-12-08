import type { CSSProperties } from "react";

import { cn } from "@/lib/utils";

/** The orb: the persona's face. Pure CSS; its colours come from the current world. */
export function Orb({ size, className }: Readonly<{ size?: number; className?: string }>) {
  const style = size === undefined ? undefined : ({ "--orb-size": `${size}px` } as CSSProperties);
  return <div aria-hidden="true" className={cn("orb", className)} style={style} />;
}
