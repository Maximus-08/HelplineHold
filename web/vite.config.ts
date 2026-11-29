import { defineConfig } from 'vite';
import react from '@vitejs/plugin-react';

declare const process: { env: Record<string, string | undefined> };
const API = process.env.WEB_DEV_API ?? 'http://localhost:8000';
const SANDBOX = process.env.WEB_DEV_SANDBOX ?? 'http://localhost:8100';

// Dev proxy mirrors nginx.conf: /api and /ws go to the api, /sandbox (prefix stripped) to the sandbox.
export default defineConfig({
  plugins: [react()],
  server: {
    proxy: {
      '/api': { target: API, changeOrigin: true },
      '/ws': { target: API.replace(/^http/, 'ws'), ws: true, changeOrigin: true },
      '/sandbox': {
        target: SANDBOX,
        ws: true,
        changeOrigin: true,
        rewrite: (path) => path.replace(/^\/sandbox/, ''),
      },
    },
  },
  build: { target: 'es2022', sourcemap: false },
});
