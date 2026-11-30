const { defineConfig, devices } = require('@playwright/test');
const fs = require('node:fs');
const path = require('node:path');

const runId = process.env.LAB10_RUN_ID || new Date().toISOString().replace(/[:.]/g, '-');
if (!/^[a-zA-Z0-9_-]+$/.test(runId)) throw new Error('Invalid LAB10_RUN_ID');
process.env.LAB10_RUN_ID = runId;
const runDir = path.join(__dirname, 'lab10', 'runs', runId);
if (fs.existsSync(runDir) && process.env.LAB10_ACTIVE_RUN !== runId) throw new Error('Run directory exists; choose a new LAB10_RUN_ID to preserve evidence');
process.env.LAB10_ACTIVE_RUN = runId;
fs.mkdirSync(path.join(runDir, 'databases'), { recursive: true });
process.env.PLAYWRIGHT_BROWSERS_PATH ||= path.join(__dirname, 'lab10', 'browser-cache');
const definitions = [
  { name: 'chromium', port: 3100, device: 'Desktop Chrome' },
  { name: 'firefox', port: 3101, device: 'Desktop Firefox' },
  { name: 'webkit', port: 3102, device: 'Desktop Safari' },
  { name: 'api', port: 3103 }
];
if (process.env.LAB10_EDGE === '1') definitions.push({ name: 'msedge', port: 3104, device: 'Desktop Chrome', channel: 'msedge' });
const selected = process.env.LAB10_PROJECTS?.split(',');
const active = definitions.filter(item => !selected || selected.includes(item.name));
if (!active.length) throw new Error('No matching LAB10_PROJECTS');

module.exports = defineConfig({
  testDir: './tests/e2e', timeout: 30000, expect: { timeout: 7000 },
  fullyParallel: false, workers: 1, retries: 0, forbidOnly: true,
  globalTeardown: require.resolve('./lab10/tools/global-teardown.cjs'),
  outputDir: path.join(runDir, 'test-results'),
  reporter: [
    ['list'],
    ['html', { outputFolder: path.join(runDir, 'html-report'), open: 'never' }],
    ['json', { outputFile: path.join(runDir, 'results.json') }],
    ['junit', { outputFile: path.join(runDir, 'results.xml') }]
  ],
  use: {
    headless: true, viewport: { width: 1440, height: 900 }, locale: 'ru-RU',
    timezoneId: 'Asia/Almaty', reducedMotion: 'reduce',
    screenshot: 'only-on-failure', trace: 'retain-on-failure'
  },
  projects: active.map(({ name, port, device, channel }) => ({
    name,
    ...(name === 'api' ? { testMatch: '**/validation-api.spec.js' } : { testIgnore: '**/validation-api.spec.js' }),
    use: { ...(device ? devices[device] : {}), viewport: { width: 1440, height: 900 }, ...(channel ? { channel } : {}), baseURL: 'http://localhost:' + port }
  })),
  webServer: active.map(({ name, port }) => ({
    command: 'node lab10/tools/test-server.cjs', url: 'http://localhost:' + port + '/api/products',
    env: {
      PORT: String(port), SHOPKZ_DB_PATH: path.join(runDir, 'databases', name + '.db'),
      SESSION_SECRET: 'lab10-isolated-' + runId + '-' + name
    },
    reuseExistingServer: false, timeout: 20000
  }))
});
