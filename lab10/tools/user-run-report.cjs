// Produce a fresh addendum from an actual user's run; historical reports stay intact.
const fs = require('node:fs');
const path = require('node:path');
const lab = path.resolve(__dirname, '..');
const runId = process.argv[2];
if (!/^[a-zA-Z0-9_-]+$/.test(runId || '')) throw new Error('Provide the run directory name');
const directory = path.join(lab, 'runs', runId);
const source = path.join(directory, 'results.json');
if (!fs.existsSync(source)) throw new Error('No finished results.json: no test outcomes can be reported.');
const report = JSON.parse(fs.readFileSync(source, 'utf8'));
const tests = [];
function visit(suite) {
  for (const spec of suite.specs || []) for (const test of spec.tests || []) {
    const result = (test.results || []).at(-1) || {};
    const error = (result.errors || []).map(item => item.message || item.value || '').join('\n').replace(/\u001b\[[0-9;]*m/g, '');
    tests.push({ title: spec.title, project: test.projectName, status: result.status || 'notRun', durationMs: result.duration ?? null, environmentError: /Executable doesn't exist|Please run the following command to download new browsers/i.test(error), error });
  }
  for (const nested of suite.suites || []) visit(nested);
}
for (const suite of report.suites || []) visit(suite);
function counts(rows) {
  return { passed: rows.filter(row => row.status === 'passed').length,
    failed: rows.filter(row => ['failed', 'timedOut', 'interrupted'].includes(row.status)).length,
    skipped: rows.filter(row => row.status === 'skipped').length,
    notRun: rows.filter(row => row.status === 'notRun').length,
    environmentErrors: rows.filter(row => row.environmentError).length };
}
const projects = [...new Set(tests.map(test => test.project))].map(name => ({ name, ...counts(tests.filter(test => test.project === name)) }));
const summary = { runId, generatedAt: new Date().toISOString(), source: 'results.json', stats: counts(tests), projects, durationMs: report.stats?.duration ?? null, tests,
  note: 'Нәтижелер осы нақты іске қосудың JSON файлынан алынды. Бұл адам жүргізген manual тексеру емес. Бұрынғы нәтижелер өзгертілген жоқ.' };
const esc = value => String(value ?? '').replace(/[&<>"']/g, x => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' })[x]);
const rows = projects.map(project => `<tr><td>${esc(project.name)}</td><td>${project.passed}</td><td>${project.failed}</td><td>${project.skipped}</td><td>${project.notRun}</td><td>${project.environmentErrors}</td></tr>`).join('');
const list = tests.map(test => `<tr><td>${esc(test.project)}</td><td>${esc(test.title)}</td><td>${esc(test.status)}</td><td>${esc(test.durationMs)}</td><td>${test.error ? `<pre>${esc(test.error)}</pre>` : ''}</td></tr>`).join('');
const html = `<!doctype html><html lang="kk"><meta charset="utf-8"><title>ShopKZ №10 - жаңа іске қосу ${esc(runId)}</title><style>body{font:15px/1.5 Arial,sans-serif;max-width:1100px;margin:32px auto;padding:0 20px;color:#172d28}h1{font-size:26px}table{border-collapse:collapse;width:100%;margin:20px 0}th,td{border:1px solid #cbd7d0;padding:9px;text-align:left;vertical-align:top;overflow-wrap:anywhere}th{background:#e9f1eb}pre{white-space:pre-wrap;font:11px/1.4 Consolas,monospace;max-width:450px}.note{padding:14px;background:#f3f6ef}a{color:#215b4b}@page{size:A4;margin:15mm}@media print{body{font-size:9pt;margin:0;padding:0}thead{display:table-header-group}tr{break-inside:avoid}pre{font-size:7pt}}</style><h1>ShopKZ №10 практикалық жұмысқа қосымша</h1><p>Іске қосу: <b>${esc(runId)}</b><br>Тіркелген уақыт: ${esc(summary.generatedAt)}</p><p class="note">${esc(summary.note)}</p><p>Өткен: <b>${summary.stats.passed}</b>; failed: <b>${summary.stats.failed}</b>; skipped: <b>${summary.stats.skipped}</b>; орындалмаған: <b>${summary.stats.notRun}</b>. Ортаға байланысты launch қатесі: ${summary.stats.environmentErrors}.</p><table><thead><tr><th>Жоба / қозғалтқыш</th><th>Passed</th><th>Failed</th><th>Skipped</th><th>Not run</th><th>Launch қатесі</th></tr></thead><tbody>${rows}</tbody></table><p><a href="html-report/index.html">Толық Playwright HTML есебі</a> · <a href="results.json">Бастапқы JSON</a></p><p>Chromium, Firefox және WebKit атаулары нақты Playwright қозғалтқыштарын білдіреді. WebKit жеке Safari тексеруі ретінде көрсетілмейді. API жобасы браузер пайдаланбайды.</p><h2>Тексерулер</h2><table><thead><tr><th>Жоба</th><th>Сценарий</th><th>Статус</th><th>мс</th><th>Қате</th></tr></thead><tbody>${list}</tbody></table></html>`;
fs.writeFileSync(path.join(directory, 'teacher-addendum.json'), JSON.stringify(summary, null, 2));
fs.writeFileSync(path.join(directory, 'teacher-addendum.html'), html);
console.log(JSON.stringify({ runId, ...summary.stats, report: path.join(directory, 'teacher-addendum.html') }, null, 2));
