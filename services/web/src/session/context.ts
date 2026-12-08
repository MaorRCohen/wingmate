import { createContext, useContext } from "react";

import type { Me } from "../api/types";

export type Session = {
  /** False until GET /me has answered once (signed in, or not). */
  ready: boolean;
  /** The signed-in account, or null when nobody is signed in. */
  me: Me | null;
  /** Replaces the account after a change the server has saved, or clears it on logout. */
  setMe: (me: Me | null) => void;
};

export const SessionContext = createContext<Session | null>(null);

export function useSession(): Session {
  const session = useContext(SessionContext);
  if (session === null) {
    throw new Error("useSession must be used inside SessionProvider");
  }
  return session;
}
