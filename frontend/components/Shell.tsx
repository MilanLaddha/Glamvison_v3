"use client";
import Link from "next/link";
import { usePathname, useRouter } from "next/navigation";
import { useEffect, useState, createContext, useContext } from "react";
import { api, sessionId } from "@/lib/api";

const Ctx = createContext<any>(null);
export const useUser = () => useContext(Ctx);
const NAV = [["Home", "/dashboard"], ["Virtual Try-On", "/vton"], ["Makeup Studio", "/makeup"], 
  ["My Creations", "/creations"], ["Settings", "/settings"]];

export function useAuth(requireAdmin = false) {
  const router = useRouter();
  const [user, setUser] = useState<any>(null);
  useEffect(() => {
    api("/users/me").then((u) => {
      if (requireAdmin && u.role !== "ADMIN") router.replace("/dashboard");
      else if (!requireAdmin && u.role === "ADMIN") router.replace("/admin");
      else setUser(u);
    }).catch(() => router.replace("/login"));
  }, []);
  return user;
}

export default function Shell({ children }: { children: React.ReactNode }) {
  const path = usePathname();
  const user = useAuth();
  useEffect(() => { if (user) api("/analytics/track", { json: { path, session_id: sessionId() } }).catch(() => {}); }, [path, !!user]);
  if (!user) return <div className="p-10 text-sm text-ink/60">Loading…</div>;
  return (
    <Ctx.Provider value={user}>
      <div className="min-h-screen md:flex">
        <aside className="border-b border-line bg-sand/60 p-5 md:min-h-screen md:w-60 md:border-b-0 md:border-r">
          <div className="font-serif text-2xl">GlamVision</div>
          <nav className="mt-4 flex flex-wrap gap-1 md:mt-8 md:flex-col">
            {NAV.map(([l, h]) => (
              <Link key={h} href={h} className={`rounded-lg px-3 py-2 text-sm ${path === h ? "bg-olive text-white" : "hover:bg-white"}`}>{l}</Link>
            ))}
          </nav>
        </aside>
        <main className="mx-auto w-full max-w-5xl p-5 md:p-10">{children}</main>
      </div>
    </Ctx.Provider>
  );
}
