import { cleanup } from "@testing-library/react";
import { afterEach, vi } from "vitest";

// jsdom has the <dialog> element but not its modal methods. A plain open attribute is enough here:
// the browser does the rest in the real app.
if (typeof HTMLDialogElement.prototype.showModal !== "function") {
  HTMLDialogElement.prototype.showModal = function showModal(this: HTMLDialogElement) {
    this.setAttribute("open", "");
  };
  HTMLDialogElement.prototype.close = function close(this: HTMLDialogElement) {
    this.removeAttribute("open");
  };
}

afterEach(() => {
  cleanup();
  vi.unstubAllGlobals();
  delete document.documentElement.dataset.theme;
});
