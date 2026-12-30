"use client";
import { useEffect, useState } from "react";
import { api, img } from "@/lib/api";

export default function Creations() {
  const [g, setG] = useState<any[]>([]); const load = () => { api("/gallery").then(setG); };
  useEffect(load, []);
  return (
    <div className="space-y-10">
      <h1 className="text-4xl">My Creations</h1>
      <section><h2 className="mb-3 text-2xl">Try-on and makeup results</h2>
        {g.length === 0 ? <p className="text-sm text-ink/60">Nothing saved yet.</p> :
          <div className="grid grid-cols-2 gap-4 md:grid-cols-4">{g.map((x) => (
            <div key={x.id}><img src={img(x.url)} className="aspect-[3/4] w-full rounded-xl object-cover" alt={x.kind} />
              <div className="mt-2 flex gap-2 text-xs"><a className="underline" href={img(x.url)} download>Download</a>
                <button className="underline" onClick={async () => { if (confirm("Delete this image permanently?")) { await api("/gallery/" + x.id, { method: "DELETE" }); load(); } }}>Delete</button></div></div>))}</div>}</section>
    </div>
  );
}
