import { useLocation } from "react-router";

/** Shows the current path in the page, so a test can read where the app has gone. */
export function LocationProbe() {
  const location = useLocation();
  return <output data-testid="location">{location.pathname}</output>;
}
