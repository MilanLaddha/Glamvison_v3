"use client";
import { useState } from "react";
export default function BeforeAfter({ before, after }: { before: string; after: string }) {
  const [p, setP] = useState(50);
  return (
    <div className="select-none">
      <div className="relative overflow-hidden rounded-xl bg-sand">
        <img src={after} alt="After" className="block w-full" />
        <img src={before} alt="Before" className="absolute inset-0 h-full w-full object-cover" style={{ clipPath: `inset(0 ${100 - p}% 0 0)` }} />
        <div className="absolute inset-y-0 w-px bg-white shadow" style={{ left: `${p}%` }} />
      </div>
      <input type="range" min={0} max={100} value={p} onChange={(e) => setP(+e.target.value)} className="mt-2 w-full accent-olive" aria-label="Before/after" />
      <div className="flex justify-between text-xs uppercase tracking-widest text-ink/60"><span>Before</span><span>After</span></div>
    </div>
  );
}
