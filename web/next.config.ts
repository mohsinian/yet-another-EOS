import type { NextConfig } from "next";

// Set only for local development (`make web-dev`): proxies /api/* to the API
// running outside Docker. In the compose stack Caddy routes /api/* to the API,
// so this stays unset and no rewrite is added.
const apiProxyUrl = process.env.API_PROXY_URL?.replace(/\/+$/, "");

const nextConfig: NextConfig = {
  output: "standalone",
  poweredByHeader: false,
  reactStrictMode: true,
  turbopack: {
    rules: {
      "*.css": {
        loaders: ["@tailwindcss/turbopack"],
        as: "*.css",
      },
    },
  },
  rewrites() {
    if (!apiProxyUrl) return [];
    return [
      {
        source: "/api/:path*",
        destination: `${apiProxyUrl}/api/:path*`,
      },
    ];
  },
};

export default nextConfig;
