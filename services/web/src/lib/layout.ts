import { useEffect, useState } from "react";

/**
 * The desktop layout starts here. index.css uses the same number for the side rail; the two must
 * change together.
 */
export const WIDE_QUERY = "(min-width: 1024px)";

/**
 * True on the desktop layout. The app shell picks where the help button and the AI label go with
 * it, so each is rendered once: in the rail on desktop, in the header and above the tab bar on mobile.
 */
export function useWideScreen(): boolean {
  const [wide, setWide] = useState(() => window.matchMedia(WIDE_QUERY).matches);
  useEffect(() => {
    const query = window.matchMedia(WIDE_QUERY);
    const onChange = () => setWide(query.matches);
    query.addEventListener("change", onChange);
    return () => query.removeEventListener("change", onChange);
  }, []);
  return wide;
}
