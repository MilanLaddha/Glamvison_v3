// BACKEND_INTERNAL_URL is read only on the Next.js server (it is NOT NEXT_PUBLIC_), so it never reaches the browser.
const backend = process.env.BACKEND_INTERNAL_URL || "http://localhost:8000";
const dev = process.env.NODE_ENV !== "production";
// Next.js injects small inline bootstrap scripts, so 'unsafe-inline' is needed for script-src without a nonce setup.
const csp = [
  "default-src 'self'",
  `script-src 'self' 'unsafe-inline'${dev ? " 'unsafe-eval'" : ""}`,
  "style-src 'self' 'unsafe-inline'",
  "img-src 'self' blob: data:",
  "connect-src 'self'",
  "object-src 'none'", "base-uri 'self'", "form-action 'self'", "frame-ancestors 'none'",
].join("; ");

export default {
  reactStrictMode: true,
  poweredByHeader: false,
  experimental: { proxyClientMaxBodySize: "25mb" }, // must match the backend request cap (2 photos x 10 MB + form fields)
  productionBrowserSourceMaps: false, // never ship source maps: the original TypeScript stays on the server
  async rewrites() {
    return [{ source: "/api/v1/:path*", destination: `${backend}/api/v1/:path*` }];
  },
  async headers() {
    return [{ source: "/:path*", headers: [
      { key: "Content-Security-Policy", value: csp },
      { key: "X-Frame-Options", value: "DENY" },
      { key: "X-Content-Type-Options", value: "nosniff" },
      { key: "Referrer-Policy", value: "no-referrer" },
      { key: "Permissions-Policy", value: "camera=(), microphone=(), geolocation=()" },
      { key: "Cache-Control", value: "no-store" },
      ...(dev ? [] : [{ key: "Strict-Transport-Security", value: "max-age=31536000; includeSubDomains" }]),
    ] }];
  },
};
