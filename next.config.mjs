/** @type {import('next').NextConfig} */
const nextConfig = {
  // Silence Turbopack warning
  turbopack: {},

  webpack: (config) => {
    // Fix for pdf.js (canvas issue)
    config.resolve.alias.canvas = false;

    // Load PDF worker correctly
    config.module.rules.push({
      test: /pdf\.worker\.min\.mjs/,
      type: 'asset/resource',
    });

    return config;
  },
};

export default nextConfig;
