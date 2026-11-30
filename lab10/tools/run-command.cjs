const fs = require('node:fs');
const path = require('node:path');
const { spawn } = require('node:child_process');
const root = path.resolve(__dirname, '../..');
const [label, task, ...extra] = process.argv.slice(2);
if (!/^[a-zA-Z0-9_-]+$/.test(label || '')) throw new Error('Provide a safe unique log label');
const npmCli = path.join(path.dirname(process.execPath), 'node_modules/npm/bin/npm-cli.js');
const cli = path.join(root, 'node_modules/@playwright/test/cli.js');
const tasks = {
  check: [npmCli, 'run', 'check'],
  jest: [npmCli, 'test', '--', '--json', '--outputFile=' + path.join(root, 'lab10/logs', label + '-jest.json')],
  system: [npmCli, 'run', 'test:system'],
  e2e: [npmCli, 'run', 'test:e2e', '--', ...extra],
  browsers: [cli, 'install', 'chromium', 'firefox', 'webkit']
};
const args = tasks[task];
if (!args) throw new Error('Unknown task');
const logPath = path.join(root, 'lab10/logs', label + '.txt');
if (fs.existsSync(logPath)) throw new Error('Evidence already exists: ' + label);
fs.mkdirSync(path.dirname(logPath), { recursive: true });
const log = fs.createWriteStream(logPath);
const startedAt = new Date().toISOString();
const start = performance.now();
const command = task === 'browsers' ? 'node node_modules/@playwright/test/cli.js install chromium firefox webkit' : 'npm ' + args.slice(1).join(' ');
log.write(command + '\nStarted: ' + startedAt + '\n');
const env = { ...process.env, PLAYWRIGHT_BROWSERS_PATH: path.join(root, 'lab10/browser-cache') };
if (task === 'system') env.SHOPKZ_SYSTEM_RESULTS = path.join(root, 'lab10/logs', label + '-system.json');
const child = spawn(process.execPath, args, { cwd: root, env, windowsHide: true });
for (const [stream, target] of [[child.stdout, process.stdout], [child.stderr, process.stderr]]) {
  stream.on('data', data => { log.write(data); target.write(data); });
}
child.on('error', error => { log.write(error.stack + '\n'); });
child.on('close', code => {
  const item = { label, command, startedAt, finishedAt: new Date().toISOString(), durationMs: Math.round(performance.now() - start), exitCode: code, log: 'logs/' + label + '.txt' };
  log.end('\n' + JSON.stringify(item) + '\n');
  const manifestPath = path.join(root, 'lab10/logs/commands.json');
  const items = fs.existsSync(manifestPath) ? JSON.parse(fs.readFileSync(manifestPath, 'utf8')) : [];
  items.push(item);
  fs.writeFileSync(manifestPath, JSON.stringify(items, null, 2));
  process.exitCode = code === 0 ? 0 : 1;
});
