import type { NextConfig } from 'next';
const config: NextConfig = {
  output: 'standalone',
  poweredByHeader: false,
  agentRules: false,
  // Lets an open tab notice a newer deployment (see lib/useFreshBuild).
  env: { NEXT_PUBLIC_BUILD: process.env.VERCEL_GIT_COMMIT_SHA || 'dev' },
  async rewrites() { return [{ source: '/api/:path*', destination: `${process.env.API_BASE_URL || 'http://127.0.0.1:8000'}/api/:path*` }]; },
};
export default config;
