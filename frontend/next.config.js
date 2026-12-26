/** @type {import('next').NextConfig} */
const nextConfig = {
  reactStrictMode: true,
  // standalone is for Docker/HF Spaces production images only.
  // Enabling it during `next dev` on Windows often corrupts `.next`.
  output: process.env.NODE_ENV === "production" ? "standalone" : undefined,
  webpack: (config, { dev }) => {
    if (dev) {
      // Avoid PackFileCacheStrategy rename errors on Desktop/OneDrive/Windows.
      config.cache = { type: "memory" };
    }
    return config;
  },
  async rewrites() {
    const backend =
      process.env.BACKEND_INTERNAL_URL || "http://127.0.0.1:8000";
    return [
      {
        source: "/api/v1/:path*",
        destination: `${backend}/api/v1/:path*`,
      },
      {
        source: "/docs",
        destination: `${backend}/docs`,
      },
      {
        source: "/redoc",
        destination: `${backend}/redoc`,
      },
    ];
  },
};

module.exports = nextConfig;
