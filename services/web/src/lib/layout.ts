import { useEffect, useState } from "react";

/**
 * The desktop layout starts here. index.css uses the same number for the side rail; the two must
 * change together.
 */
export const WIDE_QUERY = "(min-width: 1024px)";

/**
 * A phone. index.css uses the same number for the talk tab's compact row; the two must change together.
 */
export const COMPACT_QUERY = "(max-width: 600px)";

/** Whether a media query matches now, and when it changes. */
function useMedia(query: string): boolean {
  const [matches, setMatches] = useState(() => window.matchMedia(query).matches);
  useEffect(() => {
    const media = window.matchMedia(query);
    const onChange = () => setMatches(media.matches);
    media.addEventListener("change", onChange);
    return () => media.removeEventListener("change", onChange);
  }, [query]);
  return matches;
}

/**
 * True on the desktop layout. The app shell picks where the help button and the AI label go with
 * it, so each is rendered once: in the rail on desktop, in the header and above the tab bar on mobile.
 */
export function useWideScreen(): boolean {
  return useMedia(WIDE_QUERY);
}

/** True on a phone, where the talk tab shows its compact row and skips the 3D stage. */
export function useCompactScreen(): boolean {
  return useMedia(COMPACT_QUERY);
}
