const fs = require('node:fs');
const path = require('node:path');
const { spawn } = require('node:child_process');
const { randomUUID } = require('node:crypto');
const root = path.resolve(__dirname, '../..');
const flags = new Set(process.argv.slice(2));
for (const flag of flags) if (!['--full', '--skip-install', '--headed', '--plan'].includes(flag)) throw new Error('Unknown option: ' + flag);
const runId = (flags.has('--full') ? '06-full-' : '05-remaining-') + new Date().toISOString().replace(/[:.]/g, '-') + '-' + randomUUID().slice(0, 6);
const projects = flags.has('--full') ? 'chromium,firefox,webkit,api' : 'chromium,firefox,webkit';
const env = { ...process.env, PLAYWRIGHT_BROWSERS_PATH: path.join(root, 'lab10/browser-cache'), LAB10_RUN_ID: runId, LAB10_PROJECTS: projects };
delete env.LAB10_EDGE;
delete env.LAB10_ACTIVE_RUN;
const cli = path.join(root, 'node_modules/@playwright/test/cli.js');
if (!fs.existsSync(cli)) throw new Error('Playwright is missing. Stop ShopKZ, then run npm.cmd ci from the project directory.');
const plan = { runId, projects, browserCache: env.PLAYWRIGHT_BROWSERS_PATH, installBrowsers: !flags.has('--skip-install'), headless: !flags.has('--headed'), expectedScenariosIfSourceUnchanged: flags.has('--full') ? 90 : 78, output: path.join(root, 'lab10/runs', runId) };
console.log(JSON.stringify(plan, null, 2));
if (flags.has('--plan')) process.exit(0);
async function run(args, logFile) {
  return new Promise(resolve => {
    const stream = logFile ? fs.createWriteStream(logFile, { flags: 'wx' }) : null;
    stream?.write(JSON.stringify({ executable: process.execPath, args, startedAt: new Date().toISOString() }) + '\n');
    const child = spawn(process.execPath, args, { cwd: root, env, windowsHide: !flags.has('--headed') });
    child.stdout.on('data', data => { process.stdout.write(data); stream?.write(data); });
    child.stderr.on('data', data => { process.stderr.write(data); stream?.write(data); });
    child.on('error', error => { console.error(error.message); stream?.write(error.stack + '\n'); });
    child.on('close', code => { stream?.end('\nexitCode=' + code + '\n'); resolve(code === null ? 1 : code); });
  });
}
(async () => {
  fs.mkdirSync(path.join(root, 'lab10/logs'), { recursive: true });
  if (!flags.has('--skip-install')) {
    const log = path.join(root, 'lab10/logs', runId + '-browser-install.txt');
    const code = await run([cli, 'install', 'chromium', 'firefox', 'webkit'], log);
    if (code !== 0) {
      console.error('Browser installation failed. Tests were not started. Log: ' + log);
      process.exitCode = code;
      return;
    }
  }
  const args = [path.join(__dirname, 'run-command.cjs'), runId, 'e2e'];
  if (flags.has('--headed')) args.push('--headed');
  const code = await run(args);
  const source = path.join(root, 'lab10/runs', runId, 'results.json');
  if (fs.existsSync(source)) {
    const reportCode = await run([path.join(__dirname, 'user-run-report.cjs'), runId]);
    if (reportCode !== 0) process.exitCode = reportCode;
  }
  console.log('Open report: node node_modules/@playwright/test/cli.js show-report "lab10/runs/' + runId + '/html-report"');
  process.exitCode ||= code;
})().catch(error => { console.error(error); process.exitCode = 1; });
