/// <reference types="node" />
// Layout rules that jsdom cannot show are read from the stylesheet as text (jsdom does not load it).
import { readFileSync } from "node:fs";
import { resolve } from "node:path";

import { describe, expect, it } from "vitest";

const css = readFileSync(resolve(import.meta.dirname, "index.css"), "utf8");

/** The declarations of one rule, by its exact selector. */
function ruleBody(selector: string): string {
  const escaped = selector.replace(/[.*+?^${}()|[\]\\]/g, "\\$&");
  const match = new RegExp(`(?:^|\\n)${escaped} \\{([^}]*)\\}`).exec(css);
  if (!match) throw new Error(`no rule for ${selector}`);
  return match[1];
}

describe("the password's eye", () => {
  it("sits at the left end of its field", () => {
    const body = ruleBody(".field-eye");
    expect(body).toMatch(/(?:^|[;\s])left:\s*6px/);
    expect(body).toMatch(/(?:^|[;\s])position:\s*absolute/);
  });
});

describe("the settings avatar", () => {
  it("clips the orb inside its circle", () => {
    expect(ruleBody(".avatar-chip")).toMatch(/overflow:\s*hidden/);
  });

  it("floats with a small amplitude, so it stays inside the circle", () => {
    const frames = /@keyframes float-soft \{([\s\S]*?)\n\}/.exec(css);
    expect(frames?.[1]).toMatch(/translateY\(-3px\)/);
  });
});
