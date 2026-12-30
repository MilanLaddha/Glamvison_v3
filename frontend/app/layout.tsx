import "./globals.css";
export const metadata = { title: "GlamVision AI", description: "Virtual clothing and makeup try-on" };
export default function Root({ children }: { children: React.ReactNode }) {
  return <html lang="en"><body>{children}</body></html>;
}
