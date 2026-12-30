import type { NextConfig } from "next";

// In production (Vercel), set BACKEND_URL to the Render backend URL and
// /api/* is proxied to it, so the browser only talks to this origin.
// Locally BACKEND_URL is unset and the frontend calls uvicorn directly.
const backendUrl = process.env.BACKEND_URL?.replace(/\/$/, "");

const nextConfig: NextConfig = {
  async rewrites() {
    if (!backendUrl) return [];
    return [{ source: "/api/:path*", destination: `${backendUrl}/api/:path*` }];
  },
};

export default nextConfig;
