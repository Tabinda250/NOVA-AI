import type { NextConfig } from "next";
import path from "path";

const isDesktopBuild = process.env.NOVA_DESKTOP_EXPORT === "true";

const nextConfig: NextConfig = {
  ...(isDesktopBuild
    ? { output: "export" }
    : { outputFileTracingRoot: path.join(__dirname) }),
  images: {
    unoptimized: true,
  },
};

export default nextConfig;
