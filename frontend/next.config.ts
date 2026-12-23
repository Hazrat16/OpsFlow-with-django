import type { NextConfig } from "next";

const nextConfig: NextConfig = {
  // Every screen is live operational data for the signed-in user (incident
  // status, who is on call): nothing is shareable or worth serving stale.
  // So no Cache Components / Partial Prefetching: pages render per request
  // (ADR F-002).
  output: "standalone", // self-contained server for the Docker image
  poweredByHeader: false,
  turbopack: {
    rules: {
      "*.css": {
        loaders: ["@tailwindcss/turbopack"],
        as: "*.css",
      },
    },
  },
  async headers() {
    // The CSP (per-request nonce) is set in src/proxy.ts; these are static.
    return [
      {
        source: "/:path*",
        headers: [
          { key: "X-Content-Type-Options", value: "nosniff" },
          { key: "Referrer-Policy", value: "same-origin" },
          { key: "X-Frame-Options", value: "DENY" },
          { key: "Permissions-Policy", value: "camera=(), microphone=(), geolocation=()" },
        ],
      },
    ];
  },
};

export default nextConfig;
