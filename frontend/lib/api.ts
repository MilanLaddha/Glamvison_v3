// All requests go to this site's own /api/v1/* path (proxied to the backend by Next.js). The browser never learns the
// backend address, never stores a token (the session is an HttpOnly cookie) and never sees any secret.
async function raw(path: string, opts: { method?: string; json?: any; form?: FormData } = {}) {
  const headers: Record<string, string> = {};
  let body: any;
  if (opts.json !== undefined) { headers["Content-Type"] = "application/json"; body = JSON.stringify(opts.json); }
  else if (opts.form) body = opts.form;
  const r = await fetch("/api/v1" + path, { method: opts.method || (body ? "POST" : "GET"), headers, body, credentials: "same-origin" });
  if (r.status === 401 && !window.location.pathname.startsWith("/login")) window.location.href = "/login";
  return r;
}
async function fail(r: Response): Promise<never> {
  const d = await r.json().catch(() => ({}));
  throw new Error(typeof d.detail === "string" ? d.detail : Array.isArray(d.detail) ? d.detail.map((x: any) => x.msg).join("; ") : "Request failed");
}
export async function api<T = any>(path: string, opts: { method?: string; json?: any; form?: FormData } = {}): Promise<T> {
  const r = await raw(path, opts);
  if (!r.ok) await fail(r);
  return r.status === 204 ? (undefined as T) : r.json();
}
export async function apiBlob(path: string, form: FormData): Promise<Blob> {
  const r = await raw(path, { form });
  if (!r.ok) await fail(r);
  return r.blob();
}
export const img = (u?: string | null) => u || "";
export async function logout() { try { await api("/auth/logout", { method: "POST" }); } catch {} window.location.href = "/login"; }
export const sessionId = () => {
  let s = sessionStorage.getItem("gv_sid");
  if (!s) { s = crypto.randomUUID(); sessionStorage.setItem("gv_sid", s); }
  return s;
};
