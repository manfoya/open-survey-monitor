import type { NextConfig } from "next";

const nextConfig: NextConfig = {
  /* config options here */
  reactCompiler: true,
  output: "standalone",
  reactStrictMode: false,
  // « next dev » n'écrit pas de fichiers pour les assistants de code dans le projet.
  agentRules: false,
  experimental: { agentUpgrade: false },
};

export default nextConfig;
