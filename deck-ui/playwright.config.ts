import { defineConfig } from '@playwright/test';

// End-to-end checks of the Steam Deck UI against a demo bridge (see e2e/README.md).
export default defineConfig({
  testDir: './e2e',
  timeout: 60_000,
  retries: 0,
  workers: 1,
  reporter: [['list']],
  use: {
    viewport: { width: 1280, height: 800 },
    screenshot: 'only-on-failure',
    trace: 'retain-on-failure',
  },
  outputDir: './e2e/results',
});
