// Rebuild the printable report from authored content and independently recorded evidence.
// Never treats an automated observation as a human manual test execution.
const fs = require('fs');
const path = require('path');

const labDir = path.resolve(__dirname, '..');
const content = JSON.parse(fs.readFileSync(path.join(labDir, 'content.json'), 'utf8').replace(/^\uFEFF/, ''));
const summaryPath = path.join(labDir, 'results-summary.json');
const hasSummary = fs.existsSync(summaryPath);
const summary = hasSummary ? JSON.parse(fs.readFileSync(summaryPath, 'utf8').replace(/^\uFEFF/, '')) : {};
const list = value => Array.isArray(value) ? value : [];
const plain = value => value == null ? '' : typeof value === 'string' ? value : JSON.stringify(value);
const esc = value => plain(value).replace(/[&<>"']/g, ch => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' })[ch]);
const textBlock = value => Array.isArray(value) ? value.map(item => `<p>${esc(item)}</p>`).join('') : `<p>${esc(value)}</p>`;
const unordered = values => `<ul>${list(values).map(item => `<li>${esc(item)}</li>`).join('')}</ul>`;
const ordered = values => `<ol>${list(values).map(item => `<li>${esc(item)}</li>`).join('')}</ol>`;
const empty = message => `<p class="notice">${esc(message)}</p>`;
const code = value => `<code>${esc(value)}</code>`;
const pre = value => `<pre><code>${esc(value)}</code></pre>`;
const formatDuration = value => Number.isFinite(Number(value)) && value !== null && value !== '' ? `${(Number(value) / 1000).toFixed(2)} s` : 'Тіркелмеген';

function localReference(value) {
  const raw = plain(value);
  if (!raw) return null;
  const resolved = path.isAbsolute(raw) ? path.resolve(raw) : path.resolve(labDir, raw.replace(/^lab10[\\/]/, ''));
  const relative = path.relative(labDir, resolved).replace(/\\/g, '/');
  return { resolved, relative, exists: fs.existsSync(resolved) };
}

function evidenceLink(value, label) {
  if (!value) return '<span class="muted">Тіркелмеген</span>';
  if (Array.isArray(value)) return value.map(item => evidenceLink(item)).join('<br>');
  if (typeof value === 'object') {
    if (value.path || value.log || value.json || value.report) return evidenceLink(value.path || value.log || value.json || value.report, value.label || value.title);
    return code(plain(value));
  }
  const ref = localReference(value);
  return ref.exists ? `<a href="${esc(ref.relative.split('/').map(encodeURIComponent).join('/'))}">${esc(label || ref.relative)}</a>` : `<span class="muted">${esc(label || value)} (файл қолжетімсіз)</span>`;
}

function statusBadge(value) {
  const status = plain(value) || 'Тіркелмеген';
  const lower = status.toLowerCase();
  const kind = /failed|қате|сәтсіз|ашық|open|exit [1-9]/.test(lower) ? 'bad' : /passed|fixed|өтті|түзет|жабыл|exit 0/.test(lower) ? 'good' : 'neutral';
  return `<span class="badge ${kind}">${esc(status)}</span>`;
}

function table(headers, rows, className = '') {
  if (!rows.length) return empty('Нақты дерек әлі тіркелмеген.');
  return `<div class="table-wrap"><table class="${className}"><thead><tr>${headers.map(header => `<th scope="col">${esc(header)}</th>`).join('')}</tr></thead><tbody>${rows.map(row => `<tr>${row.map(cell => `<td>${cell}</td>`).join('')}</tr>`).join('')}</tbody></table></div>`;
}

function section(id, title, body, className = '') {
  return `<section id="${esc(id)}" class="section ${esc(className)}"><h2>${esc(title)}</h2>${body}</section>`;
}

function automationObservation(testCase) {
  const entry = summary.caseResults && (summary.caseResults[testCase.id] || summary.caseResults[testCase.automation]);
  if (!entry) return 'Бұл қолмен тексеру үшін автоматтандырудың жеке қорытындысы берілмеген; нақты E2E нәтижесін нәтижелер бөлімінен қараңыз.';
  if (typeof entry === 'string') return entry;
  return [entry.status, entry.details].filter(Boolean).join(': ') || 'Жеке нәтиже тіркелмеген.';
}

const cases = list(content.cases).map(testCase => ({
  ...testCase,
  actual: testCase.actual || 'Адам орындамаған.',
  status: testCase.status || 'Орындалмаған',
  automationObservation: automationObservation(testCase)
}));

const manualCards = cases.map(testCase => {
  const observation = summary.caseResults && summary.caseResults[testCase.id];
  return `<article class="test-case"><h3>${esc(testCase.id)}. ${esc(testCase.title)}</h3>${table(['Өріс', 'Мазмұны'], [
    ['Алдын ала шарттар', esc(testCase.preconditions)],
    ['Деректер', esc(testCase.data)],
    ['Қадамдар', ordered(testCase.steps)],
    ['Күтілетін нәтиже', esc(testCase.expected)],
    ['Адамның фактілік нәтижесі', esc(testCase.actual)],
    ['Адам тексеруінің статусы', statusBadge(testCase.status)],
    ['Автоматтандыруға сәйкестік', esc(testCase.automation)],
    ['Автоматты бақылау (бөлек)', esc(testCase.automationObservation) + (observation && observation.evidence ? `<br>${evidenceLink(observation.evidence)}` : '')]
  ], 'case-table')}</article>`;
}).join('');

const elementRows = list(content.elements).map(element => [esc(element.id), esc(element.name), esc(element.purpose), esc(element.state), code(element.locator)]);
const environmentRows = Object.entries(summary.environment || {}).map(([key, value]) => [esc(key), code(plain(value))]);
const commandRows = list(summary.commands).map(command => [esc(command.label), code(command.command), command.exitCode == null ? 'Тіркелмеген' : statusBadge(command.exitCode === 0 ? 'EXIT 0' : `EXIT ${command.exitCode}`), command.testCounts ? `${esc(command.testCounts.passed)} / ${esc(command.testCounts.failed)} / ${esc(command.testCounts.skipped)}<br><span class="muted">${esc(command.testCounts.type)}</span>` : '<span class="muted">Тест санағы қолданылмайды</span>', esc(formatDuration(command.durationMs)), evidenceLink(command.log)]);

const runs = list(summary.runs);
const runRows = runs.map(run => [esc(run.id), esc(run.phase), esc(run.stats && run.stats.passed), esc(run.stats && run.stats.failed), esc(run.stats && run.stats.skipped), esc(run.stats && run.stats.environmentFailed), esc(formatDuration(run.durationMs)), evidenceLink(run.report, 'HTML'), evidenceLink(run.json, 'JSON')]);
const projectRows = runs.flatMap(run => list(run.projects).map(project => [esc(run.id), esc(project.name), esc(project.engine || project.name), esc(project.passed), esc(project.failed), esc(project.skipped), esc(project.environmentFailed)]));
const responsiveRows = list(summary.responsive).map(result => [esc(result.width), esc(result.engine || result.project), statusBadge(result.status), esc(result.details), evidenceLink(result.evidence)]);

const screenshotCards = list(summary.screenshots).map((screenshot, index) => {
  const ref = localReference(screenshot.path);
  const caption = screenshot.caption || screenshot.path || `Screenshot ${index + 1}`;
  if (!ref || !ref.exists) return `<figure>${empty('Скриншот файлы қолжетімсіз; бұл сурет дәлел ретінде көрсетілмейді.')}<figcaption>${index + 1}-сурет. ${esc(caption)}</figcaption></figure>`;
  return `<figure><a href="${esc(ref.relative.split('/').map(encodeURIComponent).join('/'))}"><img src="${esc(ref.relative.split('/').map(encodeURIComponent).join('/'))}" alt="${esc(caption)}" loading="eager"></a><figcaption>${index + 1}-сурет. ${esc(caption)}<br><span class="muted">${esc(ref.relative)}</span></figcaption></figure>`;
}).join('');

const defectCards = list(summary.defects).map(defect => `<article class="defect"><h3>${esc(defect.id)}. ${esc(defect.title)}</h3>${table(['Өріс', 'Дәлел'], [
  ['Санаты / маңыздылығы', `${esc(defect.type)} / ${esc(defect.severity)}`],
  ['Қайталау қадамдары', Array.isArray(defect.steps) ? ordered(defect.steps) : esc(defect.steps)],
  ['Күтілетін нәтиже', esc(defect.expected)],
  ['Нақты нәтиже (түзетуге дейін)', esc(defect.actual)],
  ['Себеп', esc(defect.cause)],
  ['Түзету', esc(defect.fix || defect.resolution || 'Төмендегі файлдар мен retest дәлелін қараңыз.')],
  ['Өзгерген файлдар', Array.isArray(defect.files) ? defect.files.map(code).join('<br>') : code(defect.files)],
  ['Дейінгі дәлел', evidenceLink(defect.before)],
  ['Кейінгі дәлел / retest', evidenceLink(defect.after)],
  ['Статус', statusBadge(defect.status)]
], 'case-table')}</article>`).join('');

const comparisonRows = list(content.comparison).map(item => [esc(item.scenario), esc(item.manual), esc(item.automated), esc(item.difference)]);
const taskRows = list(content.tasks).map(task => [esc(task.id), esc(task.requirement), esc(task.evidence)]);
const questions = list(content.questions).map(question => `<article class="question"><h3>${question.id}. ${esc(question.question)}</h3><p>${esc(question.answer)}</p></article>`).join('');
const sourceRows = list(content.sources).map(source => [esc(source.title), /^https?:\/\//i.test(source.path || '') ? `<a href="${esc(source.path)}">${esc(source.path)}</a>` : code(source.path), esc(source.note)]);
const sourcesExtra = list(summary.sources).length ? `<h3>Қосымша ресми дереккөздер</h3><ul>${summary.sources.map(source => `<li><a href="${esc(source.url)}">${esc(source.title || source.url)}</a>${source.note ? ` - ${esc(source.note)}` : ''}</li>`).join('')}</ul>` : '';

const sourceNote = `<div class="source-note">${esc(content.sourceLimitation)}</div>`;
const manualNote = '<p class="notice">Адамның қолмен тексеруі орындалмаған. Төмендегі фактілік нәтиже мен статус адам орындаған чек-листке жатады. Автоматты іске қосу нәтижелері бөлек берілген; олар адамның қолмен тексеруі ретінде көрсетілмейді.</p>';
const engineNote = '<p>Нақты қозғалтқыш атауы сақталады: Chromium, Firefox, WebKit. Playwright Chromium жеке Google Chrome немесе Microsoft Edge іске қосуы ретінде саналмайды. WebKit нәтижесі нақты Safari құрылғыларының толық тексеруін алмастырмайды.</p>';

const contents = [
  ['scope', 'Мақсат, объект және орта'], ['ui-elements', 'UI элементтері мен locator'],
  ['manual-cases', 'Пайдаланушы сценарийлері және тест-кейстер'], ['automation', 'Автоматтандыру құрылымы'],
  ['results', 'Нақты іске қосу нәтижелері'], ['compatibility', 'Responsive және cross-browser'],
  ['screenshots', 'Скриншоттар'], ['failures', 'Қате талдауы, retest және regression'],
  ['comparison', 'Manual және automated салыстыру'], ['mapping', '20 тапсырманың сәйкестігі'],
  ['questions', '20 бақылау сұрағына жауап'], ['conclusion', 'Қорытынды'], ['sources', 'Пайдаланылған дереккөздер']
];

const style = `
@page { size: A4; margin: 16mm 14mm 17mm; }
:root { color-scheme: light; --ink: #17342e; --muted: #58716a; --line: #d8e1dc; --green: #215b4b; --soft: #f0f5f1; }
* { box-sizing: border-box; }
html { background: #e8eeea; scroll-behavior: smooth; }
body { max-width: 1080px; margin: 28px auto; background: #fff; color: #233a33; font: 15px/1.55 Arial, 'Segoe UI', sans-serif; box-shadow: 0 12px 48px #183d2d18; }
a { color: #1e624f; text-underline-offset: 2px; }
.cover { min-height: 1090px; padding: 76px 70px 60px; display: flex; flex-direction: column; justify-content: space-between; border-top: 12px solid var(--green); background: linear-gradient(145deg, #fff 45%, #eff5ef); }
.cover-top { text-transform: uppercase; letter-spacing: .1em; color: var(--muted); font-size: 13px; }
.cover h1 { max-width: 740px; margin: 32px 0 18px; font-size: 44px; line-height: 1.15; color: var(--ink); letter-spacing: -.035em; }
.subtitle { font-size: 22px; max-width: 650px; color: var(--green); }
.cover .eyebrow { letter-spacing: .18em; font-size: 13px; font-weight: bold; color: var(--green); }
.cover-fields { margin-top: 65px; font-size: 17px; line-height: 2.2; }
.cover-footer { color: var(--muted); font-size: 13px; border-top: 1px solid #bbccc1; padding-top: 20px; }
.document-body { padding: 38px 52px 58px; }
.toolbar { padding: 12px 20px; background: var(--ink); color: white; display: flex; gap: 20px; justify-content: space-between; align-items: center; }
.toolbar button { background: white; border: none; border-radius: 5px; padding: 8px 14px; font: inherit; color: var(--ink); cursor: pointer; }
.toc { padding: 22px 26px; border: 1px solid var(--line); border-left: 5px solid var(--green); background: var(--soft); margin-bottom: 36px; }
.toc ol { columns: 2; column-gap: 40px; padding-left: 22px; }
.toc li { margin-bottom: 8px; break-inside: avoid; }
h2 { color: var(--ink); font-size: 25px; line-height: 1.25; border-bottom: 2px solid var(--green); padding-bottom: 10px; margin: 36px 0 18px; }
h3 { color: var(--green); line-height: 1.35; font-size: 17px; margin: 18px 0 10px; }
p { margin: 10px 0; }
.section { margin-top: 28px; }
.source-note, .notice { padding: 14px 18px; margin: 14px 0; border-left: 4px solid #9b7941; background: #fbf8ee; color: #57472f; }
.source-note { border-left-color: var(--green); background: var(--soft); color: var(--ink); }
.muted { color: var(--muted); font-size: .91em; }
table { width: 100%; border-collapse: collapse; margin: 12px 0 20px; table-layout: fixed; font-size: 12px; line-height: 1.45; }
th, td { border: 1px solid var(--line); padding: 9px 10px; vertical-align: top; overflow-wrap: anywhere; word-break: normal; }
th { background: var(--green); color: white; text-align: left; font-weight: 600; }
tbody tr:nth-child(even) { background: #f7f9f7; }
thead { display: table-header-group; }
.ui-table th:nth-child(1) { width: 8%; }
.ui-table th:nth-child(2) { width: 14%; }
.ui-table th:nth-child(3) { width: 18%; }
.ui-table th:nth-child(4) { width: 17%; }
.ui-table th:nth-child(5) { width: 43%; }
.case-table th:first-child { width: 25%; }
.case-table td:first-child { font-weight: bold; color: var(--green); }
.case-table ol { margin: 0; padding-left: 18px; }
.test-case, .defect { margin: 24px 0; }
code { font-family: Consolas, 'Courier New', monospace; font-size: .91em; white-space: pre-wrap; overflow-wrap: anywhere; word-break: break-word; }
pre { margin: 12px 0 22px; padding: 17px 19px; background: #f1f5f2; border: 1px solid var(--line); border-radius: 4px; font-size: 12px; white-space: pre-wrap; overflow-wrap: anywhere; }
.badge { display: inline-block; padding: 2px 6px; border: 1px solid #ccd6cf; border-radius: 3px; font-size: 11px; background: #f3f5f3; color: #496054; white-space: normal; }
.badge.good { color: #1c5d3f; border-color: #a8c9b3; background: #e9f5ed; }
.badge.bad { color: #a02c31; border-color: #e5b2b5; background: #fff0f0; }
figure { margin: 25px 0; border: 1px solid var(--line); padding: 12px; background: #fafcf9; }
figure img { display: block; max-width: 100%; max-height: 630px; object-fit: contain; width: auto; height: auto; margin: 0 auto; }
figcaption { padding: 12px 6px 2px; color: var(--green); font-size: 12px; overflow-wrap: anywhere; }
.question { margin: 20px 0; }
.question h3 { margin-bottom: 7px; }
.footer-note { margin-top: 40px; padding-top: 15px; border-top: 1px solid var(--line); font-size: 12px; color: var(--muted); }
@media (max-width: 700px) { body { margin: 0; } .cover { min-height: 850px; padding: 45px 24px; } .cover h1 { font-size: 35px; } .document-body { padding: 25px 18px; } .toc ol { columns: 1; } table { font-size: 10px; } th,td { padding: 5px; } .table-wrap { overflow-x: auto; } .ui-table { min-width: 650px; } }
@media print { html, body { background: white; } body { margin: 0; max-width: none; box-shadow: none; font-size: 10pt; line-height: 1.42; } .toolbar { display: none; } .cover { min-height: 259mm; padding: 12mm 8mm 10mm; border-top-width: 3mm; break-after: page; background: white; } .cover h1 { font-size: 30pt; } .subtitle { font-size: 16pt; } .cover-fields { font-size: 12pt; } .document-body { padding: 0; } h2 { font-size: 17pt; margin-top: 9mm; break-after: avoid; } h3 { font-size: 12pt; break-after: avoid; } .toc { break-after: page; margin: 0; padding: 7mm; } .section { margin: 0; } table { font-size: 8pt; line-height: 1.35; margin-bottom: 6mm; } th,td { padding: 2mm; } table tr { break-inside: avoid; } .case-table { font-size: 8.5pt; } .test-case, .defect, .question, figure { break-inside: avoid; } .test-case { margin: 6mm 0; } figure img { max-height: 175mm; max-width: 100%; } .source-note,.notice { padding: 3mm 4mm; } pre { font-size: 8pt; padding: 4mm; break-inside: avoid; } a { color: inherit; } .table-wrap { overflow: visible; } .ui-table { min-width: 0; } .ui-table code { font-size: 7.1pt; } .badge { font-size: 7.8pt; } .footer-note { margin-top: 8mm; } }
`;

let body = '<div class="toolbar"><span>ShopKZ / Lab 10 / Қазақша есеп</span><button type="button" onclick="window.print()">Басып шығару / PDF</button></div>';
body += `<header class="cover"><div class="cover-top">Практикалық жұмыс / Бағдарламалық қамтуды тестілеу</div><div><div class="eyebrow">SHOPKZ · №10</div><h1>${esc(content.title)}</h1><p class="subtitle">${esc(content.subtitle)}</p><div class="cover-fields">${list(content.titleFields).map(field => `<div>${esc(field)}</div>`).join('')}</div></div><div class="cover-footer">Жоба: ShopKZ интернет-дүкені<br>Құжат құрастырылған уақыт: ${esc(summary.generatedAt || 'Нақты іске қосу қорытындысы әлі берілмеген')}<br>Негіз: downloadPdfUmkd.pdf, 48-50-беттер</div></header>`;
body += '<main class="document-body">';
body += `<nav class="toc" aria-label="Есеп мазмұны"><h2>Мазмұны</h2><ol>${contents.map(([id, title]) => `<li><a href="#${id}">${esc(title)}</a></li>`).join('')}</ol></nav>`;
body += section('scope', '1. Тақырып, мақсат, ShopKZ және орта', sourceNote + textBlock(content.introduction) + '<h3>Нақты тіркелген орта</h3>' + table(['Параметр', 'Мән'], environmentRows));
body += section('ui-elements', '2. UI элементтері және орнықты locator', `<p>Төменде ShopKZ бастапқы кодындағы ${list(content.elements).length} нақты басқару элементі көрсетілген. Интерфейс мәтіндері қолданбадағы орыс тіліндегі атаулармен сақталған.</p>` + table(['ID', 'Элемент', 'Мақсаты', 'Бет / күй', 'Locator'], elementRows, 'ui-table') + textBlock(content.locatorNote));
body += section('manual-cases', '3. Пайдаланушы сценарийлері және қолмен орындалатын тест-кейстер', manualNote + '<p>Толық кесте: <a href="test-cases.csv">test-cases.csv</a> (Excel үшін UTF-8 BOM) және <a href="test-cases.json">test-cases.json</a>. Төменде барлық міндетті өрістер сақталған.</p>' + manualCards);
body += section('automation', '4. Автоматтандырылған тесттердің құрылымы', textBlock(content.automationDesign) + '<h3>Login: қысқа мысал</h3>' + pre(content.examples && content.examples.login) + '<h3>Search: қысқа мысал</h3>' + pre(content.examples && content.examples.search) + '<p>Код мысалдары түсіндіру үшін қысқартылған. Орындалатын толық сценарийлер <code>tests/e2e</code> ішінде; іске қосу командалары <a href="README.md">README.md</a> файлында берілген.</p>');
body += section('results', '5. Нақты іске қосу нәтижелері', (!hasSummary ? empty('results-summary.json әлі жасалмаған. Төмендегі бос бөлімдер орындалған тексеру болып саналмайды.') : '<p>Нәтижелер тек осы жұмыс үшін жаңа орындалған командалардан алынды. Бұрынғы verification файлдары жаңа нәтиже ретінде пайдаланылмайды.</p>') + '<h3>Орнату және командалық тексерулер</h3>' + table(['Кезең', 'Команда', 'Exit code', 'Passed / Failed / Skipped', 'Ұзақтық', 'Жаңа журнал'], commandRows) + '<h3>Playwright іске қосулары</h3>' + table(['Run', 'Кезең', 'Passed', 'Failed', 'Skipped', 'Оның ішінде launch қатесі', 'Ұзақтық', 'HTML', 'JSON'], runRows) + '<p class="muted">Әр іске қосу жеке көрсетілген. Алғашқы failed, retest және regression сандары бір-біріне қосылып, бір финалдық сәтті жиынтық ретінде берілмейді. Launch қатесі failed санағына кіреді, бірақ қолданба дефекті болып саналмайды: UI сценарийінің денесі орындалмаған. Skipped немесе іске қосылмаған сценарий passed болып саналмайды. Барлық жеке нәтиже: <a href="test-results.json">test-results.json</a>.</p>');
body += section('compatibility', '6. Responsive және cross-browser нәтижелері', engineNote + table(['Run', 'Жоба', 'Қозғалтқыш', 'Passed', 'Failed', 'Skipped', 'Launch қатесі'], projectRows) + '<h3>Responsive: 360, 390, 768, 1024, 1440 px</h3><p>Тек көлденең скролл емес, негізгі батырмалар, іздеу, кіру/тіркелу формалары, себет және мобильді сүзгілер тексеріледі. Нақты қорытынды төменде немесе тиісті Playwright тестінің жеке нәтижесінде беріледі.</p>' + (responsiveRows.length ? table(['Ені (px)', 'Қозғалтқыш', 'Статус', 'Нақты байқау', 'Дәлел'], responsiveRows) : empty('Responsive өлшемдерінің жеке жинақталған кестесі берілмеген; нақты орындалған viewport сценарийлерін Playwright HTML/JSON есебінен қараңыз. Жеке кестенің жоқтығы сәтті нәтижені білдірмейді.')));
body += section('screenshots', '7. Скриншоттар және көрінетін күйдің дәлелі', '<p>Суреттер жаңа автоматты сценарийлерден алынған. Олар адамның қолмен тексеруінің дәлелі ретінде белгіленбейді. Толық өлшемін ашу үшін суретті басуға болады.</p>' + (screenshotCards || empty('Осы жинаққа жаңа сәтті сценарий скриншоттары әлі қосылмаған.')));
body += section('failures', '8. Failed Test, түзету, retest және regression', (defectCards || empty('Осы summary ішінде тіркелген ақау жоқ. Бұл өздігінен барлық тест өткенін білдірмейді; іске қосу нәтижесін бөлек қараңыз. Ойдан баг-репорт қосылмайды.')) + '<h3>Талдаудың жалпы тәртібі</h3>' + ordered(content.failureAnalysisProcedure));
body += section('comparison', '9. Manual және automated UI testing салыстыру', manualNote + table(['Бірдей сценарий', 'Адамның қолмен тексеруі', 'Автоматтандыру', 'Айырмашылығы'], comparisonRows) + textBlock(content.comparisonNote));
body += section('mapping', `10. ${content.tasksTitle || '20 тапсырманың сәйкестігі'}`, '<p>Тапсырма нөмірлері әдістеменің 49-бетіндегі тізімге сәйкес. Файлға сілтеме сол тексерудің жасалғанын көрсетеді; оның нақты өткен-өтпегені іске қосу нәтижелерімен анықталады.</p>' + table(['№', 'Әдістемедегі тапсырма', 'Файл / тексеру / есеп бөлімі'], taskRows));
body += section('questions', `11. ${content.questionsTitle || '20 бақылау сұрағына жауап'}`, questions);
body += section('conclusion', '12. Қорытынды және қалған шектеулер', textBlock(content.conclusions) + '<h3>Нақты шектеулер</h3>' + (list(summary.limitations).length ? unordered(summary.limitations) : empty(hasSummary ? 'summary ішінде қосымша шектеу тіркелмеген. Адамның қолмен тексеруі бәрібір орындалмаған статусында.' : 'Тексеру нәтижелері әлі тіркелмеген; орындалу туралы қорытынды жасауға болмайды.')) + '<h3>Өзгертілген файлдар</h3>' + (list(summary.changedFiles).length ? `<ul>${summary.changedFiles.map(file => `<li>${code(file)}</li>`).join('')}</ul>` : empty('Өзгертілген файлдардың тізімі summary ішінде әлі берілмеген.')) + '<p>Қорғауға арналған қысқа түсіндіру: <a href="DEFENSE_RU.txt">DEFENSE_RU.txt</a>. Дәл іске қосу командалары: <a href="README.md">README.md</a>.</p>');
body += section('sources', '13. Пайдаланылған дереккөздер', table(['Дереккөз', 'Файл / орын', 'Қолданылуы'], sourceRows) + sourcesExtra + '<p>Әдістеме мәтінінің жергілікті көшірмесі: <a href="methodical-text.txt">methodical-text.txt</a>. Нақты орындалу дәлелдері жоғарыдағы жаңа журналдар мен Playwright есептерінде берілген.</p>');
body += '<footer class="footer-note">ShopKZ · №10 практикалық жұмыс · Бастапқы код пен нақты орындалу дәлелдерінен құрылған есеп. Адамның қолмен тексеруі автоматтандыру нәтижесінен бөлек сақталған.</footer></main>';

const html = `<!DOCTYPE html>\n<html lang="kk"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1"><title>ShopKZ - №10 практикалық жұмыс</title><style>${style}</style></head><body>${body}</body></html>\n`;
fs.writeFileSync(path.join(labDir, 'report.html'), html, 'utf8');
fs.writeFileSync(path.join(labDir, 'test-cases.json'), JSON.stringify({
  generatedAt: summary.generatedAt || null,
  humanExecution: 'Орындалмаған',
  note: 'Адам орындауының фактілік нәтижесі және автоматты бақылау жеке өрістерде берілген.',
  cases
}, null, 2) + '\n', 'utf8');

const csvEscape = value => `"${plain(value).replace(/"/g, '""')}"`;
const csvHeaders = ['ID', 'Атауы', 'Алдын ала шарттар', 'Деректер', 'Қадамдар', 'Күтілетін нәтиже', 'Адамның фактілік нәтижесі', 'Адам статусы', 'Автоматтандыру', 'Автоматты бақылау'];
const csvRows = cases.map(testCase => [testCase.id, testCase.title, testCase.preconditions, testCase.data, list(testCase.steps).map((step, index) => `${index + 1}. ${step}`).join('\n'), testCase.expected, testCase.actual, testCase.status, testCase.automation, testCase.automationObservation]);
fs.writeFileSync(path.join(labDir, 'test-cases.csv'), '\uFEFF' + [csvHeaders, ...csvRows].map(row => row.map(csvEscape).join(';')).join('\r\n') + '\r\n', 'utf8');
console.log(JSON.stringify({ report: 'lab10/report.html', cases: cases.length, elements: list(content.elements).length, tasks: list(content.tasks).length, questions: list(content.questions).length, summaryPresent: hasSummary, runs: runs.length, screenshotsListed: list(summary.screenshots).length }, null, 2));
