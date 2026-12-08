import type { HTMLAttributes, ReactNode } from "react";

import { cn } from "@/lib/utils";

/** The page frame: the animated world behind the content, filling the viewport. */
export function World({
  children,
  className,
  ...rest
}: Readonly<HTMLAttributes<HTMLDivElement> & { children?: ReactNode }>) {
  return (
    <div className={cn("world", className)} {...rest}>
      <div className="world__glow" aria-hidden="true" />
      {children}
    </div>
  );
}
