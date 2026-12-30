"use client";
import { useState } from "react";
import { useRouter } from "next/navigation";
import { api } from "@/lib/api";

export default function Login() {
  const router = useRouter();
  const [mode, setMode] = useState<"login" | "register">("login");
  const [f, setF] = useState({ email: "", password: "", display_name: "" });
  const [err, setErr] = useState("");
  const [busy, setBusy] = useState(false);
  async function submit(e: React.FormEvent) {
    e.preventDefault(); setErr(""); setBusy(true);
    try {
      const d = await api(mode === "login" ? "/auth/login" : "/auth/register", { json: f });
      router.push(d.user.role === "ADMIN" ? "/admin" : "/dashboard"); // role comes from the server; the session itself is an HttpOnly cookie
    } catch (e: any) { setErr(e.message); } finally { setBusy(false); }
  }
  return (
    <div className="grid min-h-screen md:grid-cols-2">
      <div className="hidden bg-clay p-12 text-paper md:flex md:flex-col md:justify-end">
        <h1 className="text-5xl leading-tight">Dress it.<br />Wear it.<br />See it first.</h1>
        <p className="mt-4 max-w-sm text-sm text-paper/80">Virtual clothing and makeup try-on with suitability advice.</p>
      </div>
      <form onSubmit={submit} className="m-auto w-full max-w-sm space-y-4 p-8">
        <h2 className="text-3xl">{mode === "login" ? "Sign in" : "Create account"}</h2>
        {mode === "register" && <div><label className="label">Name</label><input className="input" value={f.display_name} onChange={(e) => setF({ ...f, display_name: e.target.value })} /></div>}
        <div><label className="label">Email</label><input className="input" type="email" required value={f.email} onChange={(e) => setF({ ...f, email: e.target.value })} /></div>
        <div><label className="label">Password</label><input className="input" type="password" required minLength={mode === "register" ? 10 : 1} value={f.password} onChange={(e) => setF({ ...f, password: e.target.value })} />
          {mode === "register" && <p className="mt-1 text-xs text-ink/60">At least 10 characters.</p>}</div>
        {err && <p className="text-sm text-red-700" role="alert">{err}</p>}
        <button className="btn w-full" disabled={busy}>{busy ? "Please wait…" : mode === "login" ? "Sign in" : "Create account"}</button>
        <button type="button" className="text-sm underline" onClick={() => { setMode(mode === "login" ? "register" : "login"); setErr(""); }}>
          {mode === "login" ? "New here? Create an account" : "Have an account? Sign in"}</button>
      </form>
    </div>
  );
}
