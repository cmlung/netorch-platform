const path = require("path");
const MonacoWebpackPlugin = require("monaco-editor-webpack-plugin");
const { patchWebpackConfig } = require("next-global-css");

/** @type {import('next').NextConfig} */
const nextConfig = {
  reactStrictMode: true,
  output: "standalone",
  outputFileTracingRoot: path.resolve(__dirname),
  transpilePackages: ["shiki"],
  webpack(config, options) {
    // Fix webpack public path for workers
    config.output.publicPath = "/_next/";

    // Fix CSS imports from node_modules (monaco-editor imports CSS)
    patchWebpackConfig(config, options);

    // Fix marked.js issue with monaco-editor
    config.resolve.alias = {
      ...config.resolve.alias,
      "../common/marked/marked.js": "marked",
    };

    // Only add Monaco plugin on client side
    if (!options.isServer) {
      config.plugins.push(
        new MonacoWebpackPlugin({
          // Languages to include
          languages: ["json", "typescript", "javascript", "python", "yaml"],
          // Output filename for workers
          filename: "static/[name].worker.js",
          // Custom language workers (for monaco-yaml)
          customLanguages: [
            {
              label: "yaml",
              entry: "monaco-yaml",
              worker: {
                id: "monaco-yaml/yamlWorker",
                entry: "monaco-yaml/yaml.worker",
              },
            },
          ],
        })
      );
    }

    // Load monaco-editor TTF fonts
    config.module.rules.push({
      test: /\.ttf$/,
      type: "asset/resource",
    });

    return config;
  },
};

module.exports = nextConfig;
