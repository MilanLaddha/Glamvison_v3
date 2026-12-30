"use client";
import { useEffect, useRef, useState } from "react";
import { api, apiBlob, img } from "@/lib/api";
import { ProfileFields, ResultModal } from "@/components/Advice";
import BeforeAfter from "@/components/BeforeAfter";

const LABEL: any = { lips: "Lips", foundation: "Foundation", blush: "Blush", contour: "Contour", highlight: "Highlight", eyeshadow: "Eyeshadow", eyeliner: "Eyeliner" };

export default function Makeup() {
  const [cfg, setCfg] = useState<any>(null);
  const [file, setFile] = useState<File | null>(null);
  const [src, setSrc] = useState(""); const [prev, setPrev] = useState("");
  const [sel, setSel] = useState<any>({});
  const [err, setErr] = useState(""); const [busy, setBusy] = useState(false);
  const [job, setJob] = useState<any>(null);
  const [profile, setProfile] = useState<any>({}); const [open, setOpen] = useState(false);
  const t = useRef<any>(null);
  useEffect(() => { api("/makeup/shades").then(setCfg); }, []);

  const body = (s: any) => { const fd = new FormData(); fd.append("file", file!); fd.append("selections", JSON.stringify(s)); return fd; };
  useEffect(() => { // debounced preview through the real pipeline at low resolution
    clearTimeout(t.current);
    if (!file || Object.keys(sel).length === 0) { setPrev(""); return; }
    t.current = setTimeout(async () => {
      setBusy(true); setErr("");
      try { const b = await apiBlob("/makeup/preview", body(sel)); setPrev((o) => { if (o) URL.revokeObjectURL(o); return URL.createObjectURL(b); }); }
      catch (e: any) { setErr(e.message); setPrev(""); } finally { setBusy(false); }
    }, 450);
    return () => clearTimeout(t.current);
  }, [file, JSON.stringify(sel)]);

  const toggle = (c: string) => { const n = { ...sel }; if (n[c]) delete n[c]; else n[c] = { shade: Object.keys(cfg.shades[c])[0], intensity: 0.6, ...(c === "lips" ? { type: "lipstick" } : {}) }; setSel(n); };
  const set = (c: string, p: any) => setSel({ ...sel, [c]: { ...sel[c], ...p } });

  async function save() {
    setErr(""); setJob({ status: "queued" });
    try {
      const fd = body(sel); fd.append("profile", JSON.stringify(profile));
      let j = await api("/makeup/jobs", { form: fd });
      while (j.status === "queued" || j.status === "running") { await new Promise((r) => setTimeout(r, 1000)); j = await api("/jobs/" + j.id); }
      setJob(j); if (j.status === "failed") setErr(j.error); else setOpen(true);
    } catch (e: any) { setErr(e.message); setJob(null); }
  }
  if (!cfg) return null;
  return (
    <div className="space-y-6">
      <h1 className="text-4xl">Makeup Studio</h1>
      <input type="file" accept="image/jpeg,image/png,image/webp" onChange={(e) => { const f = e.target.files?.[0] || null; setFile(f); setSrc(f ? URL.createObjectURL(f) : ""); setJob(null); setErr(""); }} />
      <ProfileFields fields={["undertone", "skin_depth"]} value={profile} onChange={setProfile} />
      {open && job?.result_url && <ResultModal image={img(job.result_url)} advice={job.recommendation} onClose={() => setOpen(false)} />}
      <div className="grid gap-8 md:grid-cols-2">
        <div>
          {src && prev ? <BeforeAfter before={src} after={prev} /> : src ? <img src={src} className="w-full rounded-xl" alt="Your photo" /> : <div className="grid aspect-[3/4] place-items-center rounded-xl bg-sand text-sm text-ink/60">Upload a clear, front-facing photo</div>}
          {busy && <p className="mt-2 text-xs text-ink/60">Rendering preview…</p>}
          {err && <p className="mt-2 text-sm text-red-700" role="alert">{err}</p>}
        </div>
        <div className="space-y-3">
          {cfg.categories.map((c: string) => (
            <div key={c} className="card p-4">
              <div className="flex items-center justify-between"><label className="flex items-center gap-2 text-sm font-medium"><input type="checkbox" checked={!!sel[c]} onChange={() => toggle(c)} />{LABEL[c]}</label>
                {sel[c] && <button className="text-xs underline" onClick={() => toggle(c)}>Reset</button>}</div>
              {sel[c] && <div className="mt-3 space-y-2">
                {c === "lips" && <div className="flex gap-2">{cfg.lip_types.map((x: string) => <button key={x} onClick={() => set(c, { type: x })} className={`rounded-full border px-3 py-1 text-xs ${sel[c].type === x ? "border-olive bg-olive text-white" : "border-line"}`}>{x}</button>)}</div>}
                <div className="flex flex-wrap gap-2">{Object.entries(cfg.shades[c]).map(([n, h]: any) => (
                  <button key={n} title={n} aria-label={n} onClick={() => set(c, { shade: n })} className={`h-7 w-7 rounded-full border-2 ${sel[c].shade === n ? "border-ink" : "border-transparent"}`} style={{ background: h }} />))}</div>
                <input type="range" min={0} max={1} step={0.05} value={sel[c].intensity} onChange={(e) => set(c, { intensity: +e.target.value })} className="w-full accent-olive" aria-label={LABEL[c] + " intensity"} />
              </div>}
            </div>))}
          <div className="flex flex-wrap items-center gap-3">
            <button className="btn" disabled={!file || Object.keys(sel).length === 0 || job?.status === "queued" || job?.status === "running"} onClick={save}>{job && (job.status === "queued" || job.status === "running") ? "Rendering full resolution…" : "Save to My Creations"}</button>
            {prev && <a className="btn-ghost" href={prev} download="makeup-preview.jpg">Download preview</a>}
            {job?.status === "done" && <a className="btn-ghost" href={img(job.result_url)} download="makeup.jpg">Download full result</a>}
          </div>
          {job?.status === "done" && <p className="text-sm text-green-800">Saved to My Creations.</p>}
        </div>
      </div>
    </div>
  );
}
