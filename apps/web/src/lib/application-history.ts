import { offsetOf } from "./view";

export const APPLICATION_STATUSES = ["queued", "elapsed", "submitted", "cancelled", "failed"] as const;

/** Preserve just the list filters and offset. A client-supplied URL is never a destination. */
export function applicationHistory(params: Record<string, string | string[] | undefined>) {
  const one = (name: string) => {
    const value = params[name];
    return Array.isArray(value) ? value[0] : value;
  };
  const q = one("q")?.slice(0, 120) || undefined;
  const status = APPLICATION_STATUSES.find(value => value === one("status"));
  const offset = offsetOf(one("cursor"));
  const query = new URLSearchParams();
  if (q) query.set("q", q);
  if (status) query.set("status", status);
  if (offset) query.set("cursor", String(offset));
  return { q, status, offset, suffix: query.size ? "?" + query.toString() : "" };
}
