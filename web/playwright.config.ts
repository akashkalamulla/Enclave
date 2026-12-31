import { defineConfig } from '@playwright/test';

/** The robot browser. It always tests the real build behind Caddy (compose.prod.yaml), never the building copy. */
export default defineConfig({
  testDir: 'e2e',
  outputDir: 'e2e-results/failed',
  forbidOnly: true,
  use: {
    // The robot shares the network of Caddy. Browsers treat localhost as safe without HTTPS
    baseURL: 'http://localhost:8080',
    viewport: { width: 1440, height: 780 },
    trace: 'retain-on-failure',
  },
});
