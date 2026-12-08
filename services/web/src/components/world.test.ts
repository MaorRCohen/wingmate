/// <reference types="node" />
// The frame's rule is read from the stylesheet as text. jsdom does not load index.css (css: false),
// and vitest empties every stylesheet it is asked not to process, so the file is read directly.
import { readFileSync } from "node:fs";
import { resolve } from "node:path";

import { describe, expect, it } from "vitest";

const css = readFileSync(resolve(import.meta.dirname, "../index.css"), "utf8");

/** The declarations of one rule, by its exact selector (".world" is not ".world__glow"). */
function ruleBody(selector: string): string {
  const escaped = selector.replace(/[.*+?^${}()|[\]\\]/g, "\\$&");
  const match = new RegExp(`(?:^|\\n)${escaped} \\{([^}]*)\\}`).exec(css);
  if (!match) throw new Error(`no rule for ${selector}`);
  return match[1];
}

describe("the page frame", () => {
  it("is not a scroll container: its last overflow is clip", () => {
    const body = ruleBody(".world");
    const overflows = [...body.matchAll(/(?:^|[;\s])overflow:\s*([a-z-]+)/g)].map((m) => m[1]);

    expect(overflows.at(-1)).toBe("clip");
  });

  it("is kept out of scroll anchoring, so a card change cannot move the screen", () => {
    expect(ruleBody(".world")).toMatch(/overflow-anchor:\s*none/);
  });
});
