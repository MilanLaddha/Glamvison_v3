"use client";
import { useEffect, useState } from "react";
import { useRouter } from "next/navigation";
import { api, logout } from "@/lib/api";
import { useAuth } from "@/components/Shell";

export default function Admin() {
  const user = useAuth(true); const router = useRouter();
  const [o, setO] = useState<any>(null); const [users, setUsers] = useState<any[]>([]); const [sys, setSys] = useState<any>(null); const [audit, setAudit] = useState<any[]>([]);
  const load = () => Promise.all([api("/admin/overview"), api("/admin/users"), api("/admin/system"), api("/admin/audit")]).then(([a, b, c, d]) => { setO(a); setUsers(b); setSys(c); setAudit(d); });
  useEffect(() => { if (user) load(); }, [user]);
  if (!user || !o) return <div className="p-10 text-sm">Loading…</div>;
  const toggle = async (u: any) => { if (confirm(`${u.is_blocked ? "Unblock" : "Block"} ${u.email}?`)) { await api(`/admin/users/${u.id}/${u.is_blocked ? "unblock" : "block"}`, { method: "POST" }); load(); } };
  const days = Object.entries(o.users.signups_per_day_30d) as [string, number][]; const max = Math.max(1, ...days.map((d) => d[1]));
  return (
    <div className="mx-auto max-w-6xl space-y-10 p-6 md:p-10">
      <header className="flex items-center justify-between"><h1 className="text-4xl">Admin</h1><button className="btn-ghost" onClick={logout}>Sign out</button></header>
      <p className="text-xs text-ink/60">This console shows aggregate data only. User photographs and generated images are not accessible to administrators.</p>
      <div className="grid grid-cols-2 gap-4 md:grid-cols-4">
        {[["Users", o.users.total], ["Blocked", o.users.blocked], ["Active (30d)", o.users.active_30d], ["Storage (MB)", (o.storage.total_bytes / 1048576).toFixed(1)],
          ["Try-on jobs", o.feature_usage.vton_jobs], ["Makeup jobs", o.feature_usage.makeup_jobs]].map(([l, n]: any) => (
          <div key={l} className="card"><div className="font-serif text-3xl">{n}</div><div className="label mb-0 mt-1">{l}</div></div>))}
      </div>
      <section><h2 className="mb-3 text-2xl">Traffic</h2>
        <table className="w-full text-sm"><thead><tr className="text-left text-xs uppercase tracking-widest text-ink/60"><th>Window</th><th>Visitors</th><th>Page views</th><th>Active users</th></tr></thead>
          <tbody>{["daily", "weekly", "monthly"].map((k) => <tr key={k} className="border-t border-line"><td className="py-2 capitalize">{k}</td><td>{o.traffic[k].visitors}</td><td>{o.traffic[k].page_views}</td><td>{o.traffic[k].active_users}</td></tr>)}</tbody></table></section>
      <section><h2 className="mb-3 text-2xl">Signups, last 30 days</h2>
        {days.length === 0 ? <p className="text-sm text-ink/60">No signups in this period.</p> : <div className="flex h-28 items-end gap-1">{days.map(([d, n]) => <div key={d} title={`${d}: ${n}`} className="flex-1 bg-clay" style={{ height: `${(n / max) * 100}%` }} />)}</div>}</section>
      <section><h2 className="mb-3 text-2xl">Generation outcomes</h2><pre className="card overflow-x-auto text-xs">{JSON.stringify(o.job_outcomes, null, 2)}</pre></section>
      <section><h2 className="mb-3 text-2xl">System</h2><div className="card text-sm">Database: {sys.database} · Makeup engine: {sys.makeup_engine} · Queued/running jobs: {sys.queued_jobs}<br />Try-on engine: {sys.vton.available ? "online" : "offline"} <span className="text-ink/60">({sys.vton.message})</span></div></section>
      <section><h2 className="mb-3 text-2xl">Users</h2>
        <div className="overflow-x-auto"><table className="w-full text-sm"><thead><tr className="text-left text-xs uppercase tracking-widest text-ink/60"><th>Email</th><th>Role</th><th>Joined</th><th>Last login</th><th>Status</th><th /></tr></thead>
          <tbody>{users.map((u) => <tr key={u.id} className="border-t border-line"><td className="py-2">{u.email}</td><td>{u.role}</td><td>{u.created_at.slice(0, 10)}</td><td>{u.last_login_at?.slice(0, 10) || "never"}</td><td>{u.is_blocked ? "Blocked" : "Active"}</td>
            <td>{u.role !== "ADMIN" && <button className="btn-ghost px-3 py-1" onClick={() => toggle(u)}>{u.is_blocked ? "Unblock" : "Block"}</button>}</td></tr>)}</tbody></table></div></section>
      <section><h2 className="mb-3 text-2xl">Audit log</h2>{audit.length === 0 ? <p className="text-sm text-ink/60">No admin actions yet.</p> :
        <ul className="space-y-1 text-sm">{audit.map((a, i) => <li key={i} className="text-ink/80">{a.at.slice(0, 16).replace("T", " ")} · {a.action} · {a.target_id}</li>)}</ul>}</section>
    </div>
  );
}
