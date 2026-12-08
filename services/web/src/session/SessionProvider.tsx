import { useEffect, useMemo, useState, type ReactNode } from "react";

import { api } from "../api/endpoints";
import type { Me } from "../api/types";
import { DEFAULT_WORLD } from "../worlds";
import { SessionContext } from "./context";

/**
 * Holds the signed-in account, loaded once from GET /me. A 401 (or any failure) means nobody is
 * signed in. The world of the account is set on <html> as data-theme, so the whole app re-themes at
 * once when the account changes its world.
 */
export function SessionProvider({ children }: Readonly<{ children: ReactNode }>) {
  const [ready, setReady] = useState(false);
  const [me, setMe] = useState<Me | null>(null);

  useEffect(() => {
    let active = true;
    api
      .me()
      .then((loaded) => {
        if (active) setMe(loaded);
      })
      .catch(() => {
        if (active) setMe(null);
      })
      .finally(() => {
        if (active) setReady(true);
      });
    return () => {
      active = false;
    };
  }, []);

  useEffect(() => {
    document.documentElement.dataset.theme = me?.theme ?? DEFAULT_WORLD;
  }, [me?.theme]);

  const value = useMemo(() => ({ ready, me, setMe }), [ready, me]);
  return <SessionContext.Provider value={value}>{children}</SessionContext.Provider>;
}
