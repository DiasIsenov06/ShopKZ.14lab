'use strict';
// Real seeding/guard checks in fresh disposable paths; no app or load server.
const assert = require('node:assert/strict');
const crypto = require('node:crypto');
const fs = require('node:fs');
const path = require('node:path');
const { spawnSync } = require('node:child_process');

const lab = path.resolve(__dirname, '..');
const project = path.dirname(lab);
const stamp = new Date().toISOString().replace(/[-:.]/g, '') + '-' + process.pid;
const runtime = path.join(lab, 'runtime', 'safe-seed-check-' + stamp);
const logs = path.join(lab, 'logs');
const output = path.join(logs, 'safe-seed-verification.json');
if (fs.existsSync(output)) throw new Error('Refusing to overwrite prior guard verification');
fs.mkdirSync(runtime, { recursive: true });
fs.mkdirSync(logs, { recursive: true });
const sha = file => fs.existsSync(file) ? crypto.createHash('sha256').update(fs.readFileSync(file)).digest('hex') : null;
function userHashes() {
  return Object.fromEntries(fs.readdirSync(project).filter(name => /^shopkz\.db(?:-|$)/.test(name)).sort()
    .map(name => [name, sha(path.join(project, name))]));
}
const defaultEvidence = path.join(lab, 'runtime', 'seed-evidence.json');
const defaultBefore = sha(defaultEvidence);
const userBefore = userHashes();
const cases = [];
const createdFixtureLinks = [];
let stdout = '';
let stderr = '';
const proof = { started_utc: new Date().toISOString(), runtime, cases, passed: false, load_test: false, application_server_started: false };

function seed(caseName, evidence) {
  const directory = path.join(runtime, caseName);
  const dbPath = path.join(directory, 'test.sqlite');
  const result = spawnSync(process.execPath, [path.join(lab, 'seed.cjs')], {
    cwd: project,
    env: { ...process.env, SHOPKZ_DB_PATH: dbPath, LAB11_FIXTURE: path.join(directory, 'fixture.json'), LAB11_SEED_EVIDENCE: evidence, LAB11_ACCOUNT_COUNT: '200' },
    encoding: 'utf8', windowsHide: true, timeout: 15000,
  });
  stdout += `CASE ${caseName}\n${result.stdout || ''}\n`;
  stderr += `CASE ${caseName}\n${result.stderr || ''}\n`;
  return { result, dbPath };
}

function reject(caseName, target) {
  const before = fs.existsSync(target);
  const { result, dbPath } = seed(caseName, target);
  assert.notEqual(result.status, 0, 'Unsafe evidence path unexpectedly accepted');
  assert.match(result.stderr || '', /Seed evidence/);
  assert.equal(fs.existsSync(dbPath), false, 'Rejected evidence path must be rejected before SQLite is opened');
  assert.equal(fs.existsSync(target), before, 'Rejected output target must not be created');
  cases.push({ name: caseName, passed: true, exit_code: result.status, database_created: false, rejection: result.stderr.trim() });
}

function cleanupCreatedFixtureLink(item) {
  const target = path.resolve(item.path);
  const relative = path.relative(runtime, target);
  if (!relative || relative.startsWith('..') || path.isAbsolute(relative)) throw new Error('Fixture cleanup must stay inside its own unique runtime');
  if (fs.realpathSync(path.dirname(target)) !== fs.realpathSync(runtime)) throw new Error('Unexpected physical fixture parent');
  let info;
  try { info = fs.lstatSync(target); } catch (error) { if (error.code === 'ENOENT') return { path: target, absent: true }; throw error; }
  if (!info.isSymbolicLink()) throw new Error('Fixture cleanup refuses a non-link target');
  // Remove this link itself only. Never recurse into its target directory.
  if (item.kind === 'junction') fs.rmdirSync(target);
  else fs.unlinkSync(target);
  return { path: target, removed_link_only: true, recursive: false };
}

try {
  const custom = path.join(runtime, 'valid', 'seed-proof.json');
  const { result, dbPath } = seed('valid', custom);
  assert.equal(result.status, 0, result.stderr || String(result.error));
  const evidence = JSON.parse(fs.readFileSync(custom, 'utf8'));
  const fixture = JSON.parse(fs.readFileSync(path.join(runtime, 'valid', 'fixture.json'), 'utf8'));
  assert.equal(evidence.databasePathVerified, true);
  assert.equal(fs.realpathSync(evidence.actualDatabaseList.find(item => item.name === 'main').file), fs.realpathSync(dbPath));
  assert.equal(evidence.usersCreated, 200);
  assert.equal(fixture.accounts.length, 200);
  assert.equal(new Set(fixture.accounts.map(item => item.email)).size, 200);
  assert.equal(evidence.products, 12);
  cases.push({ name: 'custom_output_works_with_real_seed', passed: true, exit_code: result.status, evidence: custom, actual_database: dbPath, unique_accounts: 200, products: 12 });

  const outside = path.join(logs, 'unsafe-seed-output-' + stamp + '.json');
  reject('outside_lexical_runtime', outside);
  assert.equal(fs.existsSync(outside), false);

  const junction = path.join(runtime, 'outside-junction');
  try {
    fs.symlinkSync(logs, junction, 'junction');
    createdFixtureLinks.push({ path: junction, kind: 'junction' });
    reject('outside_physical_runtime_via_junction', path.join(junction, 'unsafe-junction-output-' + stamp + '.json'));
  } catch (error) {
    if (!['EPERM', 'EACCES', 'ENOTSUP'].includes(error.code)) throw error;
    cases.push({ name: 'outside_physical_runtime_via_junction', skipped: true, reason: error.code });
  }

  const link = path.join(runtime, 'output-symlink.json');
  try {
    fs.symlinkSync(outside, link, 'file');
    createdFixtureLinks.push({ path: link, kind: 'file' });
    reject('symlink_evidence_target', link);
    assert.equal(fs.existsSync(outside), false);
  } catch (error) {
    if (!['EPERM', 'EACCES', 'ENOTSUP'].includes(error.code)) throw error;
    cases.push({ name: 'symlink_evidence_target', skipped: true, reason: error.code });
  }
  assert.equal(sha(defaultEvidence), defaultBefore, 'Existing default seed evidence changed');
  assert.deepEqual(userHashes(), userBefore, 'User database main/WAL/SHM changed');
  proof.passed = true;
} catch (error) {
  proof.error = error.stack || String(error);
  process.exitCode = 1;
} finally {
  proof.fixture_link_cleanup = [];
  for (const item of createdFixtureLinks) {
    try { proof.fixture_link_cleanup.push(cleanupCreatedFixtureLink(item)); }
    catch (error) {
      proof.fixture_link_cleanup.push({ path: item.path, error: String(error) });
      proof.passed = false;
      process.exitCode = 1;
    }
  }
  proof.default_seed_evidence_before = defaultBefore;
  proof.default_seed_evidence_after = sha(defaultEvidence);
  proof.default_seed_evidence_unchanged = proof.default_seed_evidence_before === proof.default_seed_evidence_after;
  proof.user_database_before = userBefore;
  proof.user_database_after = userHashes();
  proof.user_database_unchanged = JSON.stringify(proof.user_database_before) === JSON.stringify(proof.user_database_after);
  proof.finished_utc = new Date().toISOString();
  proof.passed_cases = cases.filter(item => item.passed).length;
  proof.skipped_cases = cases.filter(item => item.skipped).length;
  proof.stdout_log = path.join(logs, 'safe-seed-' + stamp + '-stdout.log');
  proof.stderr_log = path.join(logs, 'safe-seed-' + stamp + '-stderr.log');
  fs.writeFileSync(proof.stdout_log, stdout);
  fs.writeFileSync(proof.stderr_log, stderr);
  fs.writeFileSync(output, JSON.stringify(proof, null, 2) + '\n');
  console.log(JSON.stringify({ passed: proof.passed, passed_cases: proof.passed_cases, skipped_cases: proof.skipped_cases, default_seed_evidence_unchanged: proof.default_seed_evidence_unchanged, user_database_unchanged: proof.user_database_unchanged, evidence: output }));
  if (!proof.passed) console.error(proof.error);
}
