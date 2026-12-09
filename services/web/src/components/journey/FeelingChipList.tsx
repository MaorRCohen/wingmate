// The feelings of a week as chips: teal for the good ones, purple for the hard ones.

import type { JourneyFeeling } from "@/api/types";

export function FeelingChipList({ feelings }: Readonly<{ feelings: readonly JourneyFeeling[] }>) {
  return (
    <span className="feeling-row">
      {feelings.map((feeling) => (
        <span key={feeling.id} className={`feeling-chip feeling-chip--${feeling.group}`}>
          {feeling.label}
        </span>
      ))}
    </span>
  );
}
