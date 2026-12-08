import { render } from "@testing-library/react";
import { MemoryRouter } from "react-router";

import { AppProviders, AppRoutes } from "@/App";

import { LocationProbe } from "./LocationProbe";

/** The whole app at a path, in memory, with the same providers and routes as the real page. */
export function renderApp(path: string) {
  return render(
    <MemoryRouter initialEntries={[path]}>
      <AppProviders>
        <AppRoutes />
        <LocationProbe />
      </AppProviders>
    </MemoryRouter>,
  );
}

/** The path the app is on now. */
export function currentPath(): string {
  return document.querySelector("[data-testid='location']")?.textContent ?? "";
}
