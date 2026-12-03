import tailwindcss from '@tailwindcss/vite';
import react from '@vitejs/plugin-react';
import { fileURLToPath } from 'node:url';
import { defineConfig } from 'vitest/config';

const django = 'http://127.0.0.1:8000';

export default defineConfig({
  plugins: [react(), tailwindcss()],
  resolve: { alias: { '@shared': fileURLToPath(new URL('./src/shared', import.meta.url)) } },
  server: {
    // Same origin as far as the browser knows, so cookies and CSRF work as in production.
    proxy: Object.fromEntries(
      ['/api', '/accounts', '/admin', '/media', '/static'].map((path) => [path, { target: django, changeOrigin: false }]),
    ),
  },
  test: { environment: 'jsdom', setupFiles: './src/test-setup.ts', globals: true, testTimeout: 30_000 },
});
