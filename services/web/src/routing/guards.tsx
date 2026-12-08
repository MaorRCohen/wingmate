// The route decisions, from GET /me (held by the session):
//   no account          -> /login
//   tutorial not done   -> /welcome
//   otherwise           -> /app/talk
// The tutorial page is the only one that is open before the tutorial is done.

import type { ReactNode } from "react";
import { Navigate } from "react-router";

import { World } from "../components/World";
import { useSession } from "../session/context";
import { destinationFor } from "./destination";

/** "/": waits for GET /me, then goes where the account belongs. */
export function HomeRedirect() {
  const { ready, me } = useSession();
  if (!ready) return <World aria-busy="true" />;
  return <Navigate to={destinationFor(me)} replace />;
}

/**
 * Wraps a page that needs an account. `tutorial` marks the tutorial page itself: it is open while
 * the tutorial is not done, and an account that finished it goes to the app instead.
 */
export function RequireAccount({
  tutorial = false,
  children,
}: Readonly<{ tutorial?: boolean; children: ReactNode }>) {
  const { ready, me } = useSession();
  if (!ready) return <World aria-busy="true" />;
  if (me === null) return <Navigate to="/login" replace />;
  if (tutorial) {
    return me.onboarding_done ? <Navigate to="/app/talk" replace /> : children;
  }
  return me.onboarding_done ? children : <Navigate to="/welcome" replace />;
}
