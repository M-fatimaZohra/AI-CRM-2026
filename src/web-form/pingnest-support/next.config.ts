import type { NextConfig } from "next";

const nextConfig: NextConfig = {
  async rewrites() {
    return [
      {
        source: "/api/support/:path*",
        destination: "http://localhost:8000/support/:path*",
      },
    ];
  },
};

export default nextConfig;
