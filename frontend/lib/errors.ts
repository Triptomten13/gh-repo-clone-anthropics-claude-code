/** Turn an API error into one readable line. Handles the creator's {message, errors[]} and FastAPI request validation
 *  ([{loc, msg}, …]); never returns an empty string, so an error is never shown as nothing. */
export function readError(e: unknown): string {
  const m = (e as Error)?.message ?? String(e);
  try {
    const j = JSON.parse(m);
    if (Array.isArray(j)) {
      // eslint-disable-next-line @typescript-eslint/no-explicit-any -- validation entries are untyped JSON
      return j.map((x: any) => `${(x?.loc ?? []).slice(-1)[0] ?? "input"}: ${x?.msg ?? "invalid"}`).join(" · ") || m;
    }
    // eslint-disable-next-line @typescript-eslint/no-explicit-any -- error payloads are untyped JSON
    return [j?.message, ...(j?.errors ?? []).map((x: any) => `${x.field}: ${x.message}`)].filter(Boolean).join(" · ") || m;
  } catch {
    return m;
  }
}
