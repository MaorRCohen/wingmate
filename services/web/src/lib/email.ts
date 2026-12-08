/**
 * A quick check that an address has text before one "@", a dot in the domain and no spaces. It is
 * not a full check: the server validates the address properly, and this only catches typos early.
 */
export function looksLikeEmail(value: string): boolean {
  const text = value.trim();
  const parts = text.split("@");
  if (parts.length !== 2) return false;
  const [local, domain] = parts;
  const dot = domain.lastIndexOf(".");
  return local.length > 0 && dot > 0 && dot < domain.length - 1 && !/\s/.test(text);
}
