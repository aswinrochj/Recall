import type { NextConfig } from "next";

// The browser only ever talks to this web app. Requests to /api/* are forwarded to the
// FastAPI server, so the session cookie is first-party (same site) and no CORS is needed.
const API_URL = process.env.API_INTERNAL_URL ?? "http://localhost:8000";

const nextConfig: NextConfig = {
  cacheComponents: true,
  partialPrefetching: true,
  turbopack: {
    rules: {
      "*.css": {
        loaders: ["@tailwindcss/turbopack"],
        as: "*.css",
      },
    },
  },
  experimental: {
    proxyClientMaxBodySize: "25mb", // paper uploads are up to 20 MB
  },
  async rewrites() {
    return [{ source: "/api/:path*", destination: `${API_URL}/:path*` }];
  },
};

export default nextConfig;
