"use client";
import { useEffect, useRef } from "react";

const OPTIONS: Record<string, string[]> = {
  undertone: ["warm", "cool", "neutral"], skin_depth: ["fair", "medium", "tan", "deep"],
  body_shape: ["hourglass", "pear", "apple", "rectangle", "inverted-triangle"], size: ["XS", "S", "M", "L", "XL", "XXL"],
  garment_size: ["XS", "S", "M", "L", "XL", "XXL"], silhouette: ["fitted", "regular", "oversized", "structured"],
};

export function ProfileFields({ fields, value, onChange }: { fields: string[]; value: any; onChange: (v: any) => void }) {
  return <div className="grid grid-cols-2 gap-3 md:grid-cols-3">{fields.map((f) => (
    <label key={f} className="label">{f.replace("_", " ")}
      <select className="input" value={value[f] || ""} onChange={(e) => { const n = { ...value, [f]: e.target.value }; if (!e.target.value) delete n[f]; onChange(n); }}>
        <option value="">Choose</option>{OPTIONS[f].map((o) => <option key={o}>{o}</option>)}
      </select></label>))}</div>;
}

export function ResultModal({ image, advice, onClose }: { image: string; advice: any; onClose: () => void }) {
  const ref = useRef<HTMLDialogElement>(null);
  useEffect(() => { ref.current?.showModal(); }, []);
  return (
    <dialog ref={ref} onClose={onClose} className="w-[min(92vw,860px)] rounded-2xl bg-paper p-5 backdrop:bg-ink/60">
      <div className="grid grid-cols-2 gap-2 sm:gap-4">
        <div className="card min-w-0"><h2 className="mb-3 text-lg sm:text-2xl">Your try-on</h2><img src={image} alt="Generated result" className="w-full rounded-xl" />
          <a className="btn-ghost mt-3" href={image} download="result.jpg">Download</a></div>
        <div className="card min-w-0"><h2 className="mb-3 text-lg sm:text-2xl">Recommendation</h2>
          {advice ? <><p className="font-serif text-xl sm:text-3xl">{advice.verdict}</p>
            <ul className="mt-3 space-y-2 text-sm">{[...advice.reasons, ...advice.tips].map((r: string) => <li key={r}>{r}</li>)}</ul>
            <p className="mt-3 text-xs text-ink/60">{advice.note}</p></>
            : <p className="text-sm">Fill in all your details to get a recommendation.</p>}</div>
      </div>
      <button className="btn mt-4" onClick={() => ref.current?.close()}>Close</button>
    </dialog>
  );
}
