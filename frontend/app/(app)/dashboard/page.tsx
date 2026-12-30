import Link from "next/link";

export default function Dashboard() {
  return (
    <div className="space-y-8"><h1 className="text-4xl">Where would you like to start?</h1>
      <div className="grid grid-cols-2 gap-3 sm:gap-6">
        {[["Virtual Clothing Try-On", "/vton", "Preview a garment on your photo.", "Explore VTON"], ["Makeup Try-On", "/makeup", "Experiment with makeup looks.", "Explore Makeup"]].map(([t, h, s, a]) => (
          <Link key={h} href={h} className="card flex min-w-0 min-h-64 flex-col justify-end transition hover:-translate-y-1 hover:border-ink motion-reduce:transform-none">
            <h2 className="text-3xl">{t}</h2><p className="mt-2 text-sm text-ink/70">{s}</p><span className="btn mt-4 self-start">{a}</span></Link>))}
      </div></div>
  );
}
