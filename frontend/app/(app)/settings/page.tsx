"use client";
import { useState } from "react";
import { useRouter } from "next/navigation";
import { api, logout } from "@/lib/api";
import { useUser } from "@/components/Shell";

export default function Settings() {
  const user = useUser(); const router = useRouter();
  const [name, setName] = useState(user.display_name); const [consent, setConsent] = useState(user.training_consent); const [msg, setMsg] = useState("");
  const out = () => { window.location.href = "/login"; };
  return (
    <div className="max-w-xl space-y-8">
      <h1 className="text-4xl">Settings</h1>
      <section className="card space-y-3"><h2 className="text-xl">Profile</h2><div className="text-sm text-ink/60">{user.email}</div>
        <input className="input" value={name} onChange={(e) => setName(e.target.value)} />
        <button className="btn" onClick={async () => { await api("/users/me", { method: "PATCH", json: { display_name: name } }); setMsg("Profile saved."); }}>Save</button></section>
      <section className="card space-y-2"><h2 className="text-xl">Help improve our models</h2>
        <p className="text-sm text-ink/70">Off by default. Your photos are never used for training unless you turn this on, and you can withdraw at any time.</p>
        <label className="flex items-center gap-2 text-sm"><input type="checkbox" checked={consent} onChange={async (e) => { setConsent(e.target.checked); await api("/users/me/consent", { method: "PUT", json: { enabled: e.target.checked } }); }} />Allow my images to be used for model improvement</label></section>
      <section className="card space-y-3"><h2 className="text-xl">Account</h2><div className="flex gap-3"><button className="btn-ghost" onClick={logout}>Sign out</button>
        <button className="btn-ghost text-red-700" onClick={async () => { const pw = prompt("Enter your password to permanently delete your account and all images"); if (pw) { try { await api("/users/me/delete", { json: { password: pw } }); out(); } catch (e: any) { setMsg(e.message); } } }}>Delete account</button></div></section>
      {msg && <p className="text-sm text-green-800">{msg}</p>}
    </div>
  );
}
