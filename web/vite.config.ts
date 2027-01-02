import tailwindcss from '@tailwindcss/vite';
import react from '@vitejs/plugin-react';
import { defineConfig } from 'vitest/config';

export default defineConfig({
  plugins: [react(), tailwindcss()],
  server: {
    host: true,
    port: 5173,
    strictPort: true,
    // The browser knows only this address. So cookies and passkeys work as they will behind Caddy.
    // xfwd: Vite tells the server the address of the visitor, as Caddy does.
    proxy: { '/api': { target: 'http://api:8000', ws: true, xfwd: true } },
    // Windows does not tell Docker about a saved file, so Vite looks by itself
    watch: { usePolling: true, interval: 300 },
  },
  // Vite packs small files into the page as data: addresses. The strict page rules forbid that.
  build: { assetsInlineLimit: 0 },
  test: {
    environment: 'jsdom',
    // The tests in e2e/ are for the robot browser, not for Vitest
    include: ['src/**/*.test.{ts,tsx}'],
    setupFiles: './src/test/setup.ts',
    // When a check on GitHub is red, docker/failed_tests.py makes public notes from this report
    reporters: ['default', ['junit', { outputFile: '/tmp/vitest.xml' }]],
  },
});
