export function readSafeReturnTo(search: string): string | null {
  const value = new URLSearchParams(search).get("returnTo");
  if (!value) return null;
  if (!value.startsWith("/") || value.startsWith("//")) return null;
  return value;
}

export function deriveReturnTo(pathname: string, search: string): string | null {
  const preserved = readSafeReturnTo(search);
  if (preserved) return preserved;
  if (!pathname.startsWith("/jobs/")) return null;
  return `${pathname}${search}`;
}

export function withReturnTo(pathname: string, returnTo: string | null): string {
  if (!returnTo) return pathname;
  const params = new URLSearchParams();
  params.set("returnTo", returnTo);
  return `${pathname}?${params.toString()}`;
}
