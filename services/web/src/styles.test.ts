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

describe("the wordmark on the login and signup pages", () => {
  it("is centred, above the bubble and the card", () => {
    const body = ruleBody(".wordmark--centre");
    expect(body).toMatch(/text-align:\s*center/);
    expect(body).toMatch(/font-size:\s*26px/);
  });
});

describe("the password's eye", () => {
  it("sits at the left end of its field", () => {
    const body = ruleBody(".field-eye");
    expect(body).toMatch(/(?:^|[;\s])left:\s*6px/);
    expect(body).toMatch(/(?:^|[;\s])position:\s*absolute/);
  });
});

describe("the avatar", () => {
  it("draws its halo in the world's two glow colours", () => {
    const body = ruleBody(".avatar-animal__halo");
    expect(body).toMatch(/var\(--halo-a\)/);
    expect(body).toMatch(/var\(--halo-b\)/);
  });

  it("is a round stage with no frame, so the animal stays in its circle", () => {
    const body = ruleBody(".avatar-animal__stage");
    expect(body).toMatch(/border-radius:\s*50%/);
    expect(body).toMatch(/border:\s*0/);
  });

  it("shows the picker six tiles a row, and four on a phone", () => {
    expect(ruleBody(".avatar-picker")).toMatch(/repeat\(6,/);
    expect(css).toMatch(/\n {2}\.avatar-picker \{\n {4}grid-template-columns: repeat\(4,/);
  });
});
