/** Next.js settings. Every secret comes from the one .env file in the root folder. */
import { existsSync } from "node:fs";
import type { NextConfig } from "next";

if (existsSync("../.env")) process.loadEnvFile("../.env");

const nextConfig: NextConfig = {
  images: {
    remotePatterns: [new URL("https://lh3.googleusercontent.com/**")],
  },
  devIndicators: { position: "bottom-left" },
  experimental: {
    agentFeedback: true,
  },
  turbopack: {
    rules: {
      "*.css": {
        loaders: ["@tailwindcss/turbopack"],
        as: "*.css",
      },
    },
  },
};

export default nextConfig;
