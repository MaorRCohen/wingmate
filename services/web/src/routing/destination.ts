import type { Me } from "../api/types";

/** Where an account goes from the outside: the login without one, the tutorial until it is done, the app after. */
export function destinationFor(me: Me | null): string {
  if (me === null) return "/login";
  return me.onboarding_done ? "/app/talk" : "/welcome";
}
