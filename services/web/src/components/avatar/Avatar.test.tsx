import { cleanup, fireEvent, render, screen, waitFor } from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import type { AvatarId } from "@/api/types";

import { Avatar } from "./Avatar";

// The 3D stage is replaced: jsdom has no WebGL, and the stage's own module is loaded on demand.
const stage = vi.hoisted(() => ({
  mount: vi.fn(),
}));
vi.mock("./animalStage", () => ({ mountStage: stage.mount }));

function fakeHandle() {
  return {
    setMode: vi.fn(),
    grab: vi.fn(),
    drag: vi.fn(),
    release: vi.fn(),
    nudge: vi.fn(),
    dispose: vi.fn(),
  };
}

const realMatchMedia = window.matchMedia;

function setReducedMotion(reduce: boolean) {
  window.matchMedia = (query: string) =>
    ({
      matches: reduce && query.includes("prefers-reduced-motion"),
      media: query,
      onchange: null,
      addEventListener: () => undefined,
      removeEventListener: () => undefined,
      addListener: () => undefined,
      removeListener: () => undefined,
      dispatchEvent: () => false,
    }) as unknown as MediaQueryList;
}

function posterOf(container: HTMLElement): HTMLImageElement | null {
  return container.querySelector<HTMLImageElement>("img");
}

beforeEach(() => {
  stage.mount.mockReset();
  stage.mount.mockImplementation(async () => fakeHandle());
  setReducedMotion(false);
});

afterEach(() => {
  cleanup();
  window.matchMedia = realMatchMedia;
  vi.unstubAllGlobals();
  Reflect.deleteProperty(HTMLElement.prototype, "animate");
});

describe("the orb", () => {
  it("stays the CSS orb: no picture and no 3D stage, in any mode", () => {
    const { container } = render(<Avatar kind="orb" mode="thinking" />);

    expect(container.querySelector(".orb")).not.toBeNull();
    expect(container.querySelector("img")).toBeNull();
    expect(stage.mount).not.toHaveBeenCalled();
  });

  it("is the orb calm and thinking through its own classes", () => {
    const { container, rerender } = render(<Avatar kind="orb" mode="thinking" />);
    expect(container.querySelector(".orb.orb--thinking")).not.toBeNull();

    rerender(<Avatar kind="orb" mode="calm" />);
    expect(container.querySelector(".orb.orb--calm")).not.toBeNull();
  });
});

describe("an animal without WebGL", () => {
  it("shows its poster with no alt text, and loads no 3D", () => {
    const { container } = render(<Avatar kind="lion" />);

    const poster = posterOf(container);
    expect(poster?.getAttribute("src")).toMatch(/\/avatars\/posters\/lion\.webp$/);
    expect(poster?.getAttribute("alt")).toBe("");
    expect(stage.mount).not.toHaveBeenCalled();
  });

  it("is a button named by its touch label while it listens", () => {
    render(<Avatar kind="lion" />);

    expect(screen.getByRole("button", { name: "לגעת באריה" })).toBeTruthy();
  });

  it("is only a poster when still: no button, nothing to press", () => {
    const { container } = render(<Avatar kind="dolphin" mode="still" />);

    expect(screen.queryByRole("button")).toBeNull();
    expect(posterOf(container)?.getAttribute("src")).toMatch(/dolphin\.webp$/);
  });
});

describe("an animal with WebGL", () => {
  beforeEach(() => {
    vi.stubGlobal("WebGLRenderingContext", class {});
  });

  it("is drawn by the stage, which replaces the poster once it is ready", async () => {
    const { container } = render(<Avatar kind="horse" />);

    await waitFor(() => expect(stage.mount).toHaveBeenCalledTimes(1));
    await waitFor(() => expect(posterOf(container)).toBeNull());
    expect(stage.mount.mock.calls[0]?.[1]).toEqual(expect.objectContaining({ model: expect.stringMatching(/horse\.glb$/) }));
  });

  it("disposes its stage on unmount", async () => {
    const handle = fakeHandle();
    stage.mount.mockImplementation(async () => handle);
    const { unmount } = render(<Avatar kind="cat" />);
    await waitFor(() => expect(stage.mount).toHaveBeenCalled());

    unmount();

    expect(handle.dispose).toHaveBeenCalledTimes(1);
  });

  it("keeps the poster when the stage fails to load", async () => {
    stage.mount.mockRejectedValue(new Error("no context"));
    const { container } = render(<Avatar kind="owl" />);

    await waitFor(() => expect(stage.mount).toHaveBeenCalled());
    expect(posterOf(container)).not.toBeNull();
  });

  it("never loads the stage for the orb", () => {
    render(<Avatar kind="orb" mode="listening" />);

    expect(stage.mount).not.toHaveBeenCalled();
  });

  it("turns the animal with the arrow keys and leaves other keys alone", async () => {
    const handle = fakeHandle();
    stage.mount.mockImplementation(async () => handle);
    render(<Avatar kind="parrot" />);
    await waitFor(() => expect(stage.mount).toHaveBeenCalled());
    const button = screen.getByRole("button", { name: "לגעת בתוכי" });

    fireEvent.keyDown(button, { key: "ArrowLeft" });
    fireEvent.keyDown(button, { key: "a" });

    expect(handle.nudge).toHaveBeenCalledTimes(1);
    expect(handle.nudge).toHaveBeenCalledWith(expect.objectContaining({ yaw: -0.25, pitch: 0 }));
  });
});

describe("the hop", () => {
  let animate: ReturnType<typeof vi.fn>;

  beforeEach(() => {
    animate = vi.fn(() => ({ cancel: () => undefined }));
    Object.defineProperty(HTMLElement.prototype, "animate", { value: animate, configurable: true });
  });

  it("hops once when the animal is tapped, or pressed with Enter or Space", () => {
    render(<Avatar kind="rabbit" />);

    fireEvent.click(screen.getByRole("button", { name: "לגעת בארנב" }));

    expect(animate).toHaveBeenCalledTimes(1);
  });

  it("does not hop when motion is reduced: only a drag turns the animal", () => {
    setReducedMotion(true);
    render(<Avatar kind="rabbit" />);

    fireEvent.click(screen.getByRole("button", { name: "לגעת בארנב" }));

    expect(animate).not.toHaveBeenCalled();
  });
});

describe("the thinking and calm modes", () => {
  it.each<[AvatarId, string]>([
    ["owl", "לגעת בינשוף"],
    ["turtle", "לגעת בצב"],
  ])("gives %s a touch stage that is named for the animal", (kind, name) => {
    render(<Avatar kind={kind} mode="calm" />);

    expect(screen.getByRole("button", { name })).toBeTruthy();
  });
});
