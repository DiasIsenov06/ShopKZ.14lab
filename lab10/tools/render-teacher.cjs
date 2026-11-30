// A concise teacher-facing report based on previously recorded evidence.
// New user runs belong to teacher-addendum.html, never to the historical results.
const fs = require('node:fs');
const path = require('node:path');
const lab = path.resolve(__dirname, '..');
const contentPath = path.join(lab, 'teacher-content.json');
const c = JSON.parse(fs.readFileSync(contentPath, 'utf8').replace(/^\uFEFF/, ''));
if (c.elements.length !== 10 || c.tasks.length !== 20 || c.defects.length !== 6 || c.screenshots.length !== 2) throw new Error('Unexpected teacher report structure');

const esc = value => String(value ?? '').replace(/[&<>"']/g, ch => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' })[ch]);
const list = values => Array.isArray(values) ? values : [];
const ps = values => list(values).map(text => `<p>${esc(text)}</p>`).join('');
const ul = values => `<ul>${list(values).map(text => `<li>${esc(text)}</li>`).join('')}</ul>`;
const pre = text => `<pre><code>${esc(text)}</code></pre>`;
const number = value => value == null ? '—' : esc(value);
const section = (id, title, body) => `<section id="${id}"><h2>${esc(title)}</h2>${body}</section>`;
const table = (heads, rows, className = '') => `<div class="table-wrap"><table class="${className}"><thead><tr>${heads.map(head => `<th>${esc(head)}</th>`).join('')}</tr></thead><tbody>${rows.map(row => `<tr>${row.map(cell => `<td>${cell}</td>`).join('')}</tr>`).join('')}</tbody></table></div>`;
const href = relative => relative.split('/').map(encodeURIComponent).join('/');
const localLink = (relative, label) => `<a href="${href(relative)}">${esc(label || relative)}</a>`;
const badge = value => `<span class="badge ${/Ішінара|шектеуі|Edge-де/.test(value) ? 'partial' : 'complete'}">${esc(value)}</span>`;

for (const shot of c.screenshots) if (!fs.existsSync(path.join(lab, shot.path))) throw new Error('Missing evidence image: ' + shot.path);
for (const reference of c.fullMaterialRefs) if (!fs.existsSync(path.join(lab, reference.path))) throw new Error('Missing full report reference: ' + reference.path);

const css = `
@page { size: A4; margin: 15mm 14mm 17mm; }
* { box-sizing: border-box; }
html { background: #e9eeeb; color: #172d27; }
body { margin: 26px auto; max-width: 1060px; background: white; font: 14px/1.55 Arial, sans-serif; box-shadow: 0 8px 34px #12332215; }
.toolbar { display: flex; align-items: center; justify-content: space-between; padding: 14px 34px; border-bottom: 1px solid #d5dfd9; font-size: 12px; }
.toolbar button { border: 1px solid #285545; border-radius: 5px; background: #285545; color: white; padding: 9px 15px; cursor: pointer; }
.cover { min-height: 690px; padding: 65px 56px 44px; border-top: 9px solid #285545; display: flex; flex-direction: column; }
.eyebrow { font-weight: bold; color: #45675b; font-size: 12px; letter-spacing: 1px; }
h1 { color: #173e31; font-size: 33px; line-height: 1.22; max-width: 750px; margin: 46px 0 15px; }
.subtitle { color: #416459; font-size: 20px; max-width: 700px; }
.cover-fields { margin-top: 50px; font-size: 15px; }
.blank { display: inline-block; min-width: 250px; height: 20px; border-bottom: 1px solid #81968b; }
.cover-date { margin-top: auto; padding-top: 50px; color: #637a6f; font-size: 12px; }
main { padding: 15px 48px 48px; }
section { margin: 34px 0; }
h2 { font-size: 21px; line-height: 1.3; color: #214d3c; margin: 28px 0 13px; }
h3 { font-size: 15px; color: #214d3c; margin: 18px 0 9px; }
p { margin: 9px 0; }
a { color: #235f4b; text-underline-offset: 2px; }
ul { padding-left: 20px; }
li { margin: 5px 0; }
.notice { padding: 13px 16px; background: #f7f4e9; border-left: 4px solid #ad8d40; margin: 16px 0; }
.note { color: #5b7066; font-size: 12px; }
.lead { font-size: 15px; }
.table-wrap { overflow-x: auto; margin: 14px 0 18px; }
table { width: 100%; border-collapse: collapse; font-size: 12px; line-height: 1.43; table-layout: fixed; }
th, td { border: 1px solid #d5dfd9; padding: 9px; text-align: left; vertical-align: top; overflow-wrap: anywhere; }
th { background: #285545; color: white; font-weight: bold; }
tbody tr:nth-child(even) { background: #f5f8f5; }
thead { display: table-header-group; }
.environment th:first-child { width: 25%; }
.ui-table th:nth-child(1) { width: 18%; }.ui-table th:nth-child(2) { width: 29%; }.ui-table th:nth-child(3) { width: 53%; }
.results-table th:first-child { width: 35%; }.results-table th:nth-child(2),.results-table th:nth-child(3),.results-table th:nth-child(4) { width: 9%; }.results-table th:last-child { width: 38%; }
.tasks-table th:nth-child(1) { width: 5%; }.tasks-table th:nth-child(2) { width: 31%; }.tasks-table th:nth-child(3) { width: 20%; }.tasks-table th:nth-child(4) { width: 44%; }
.defects-table th:first-child { width: 12%; }.defects-table th:nth-child(2) { width: 37%; }.defects-table th:nth-child(3) { width: 51%; }
code { font-family: Consolas, 'Courier New', monospace; font-size: .9em; overflow-wrap: anywhere; }
pre { padding: 14px; background: #f0f5f1; border: 1px solid #d8e1db; white-space: pre-wrap; overflow-wrap: anywhere; line-height: 1.45; font-size: 11px; }
.badge { display: inline-block; border: 1px solid #b8ccbe; padding: 2px 5px; border-radius: 3px; font-size: 11px; }
.complete { color: #22503b; background: #edf5ee; }.partial { color: #795e1a; border-color: #e1cf98; background: #fbf5e5; }
.shot-grid { display: grid; grid-template-columns: 1.3fr 1fr; gap: 18px; align-items: start; }
figure { margin: 10px 0; border: 1px solid #d8e1db; padding: 10px; background: #fbfcfa; }
figure img { display: block; width: 100%; height: 300px; object-fit: contain; object-position: top center; }
figcaption { margin-top: 9px; font-size: 11px; color: #47695b; }
.footer { margin-top: 32px; border-top: 1px solid #d8e1db; padding-top: 12px; color: #61756b; font-size: 11px; }
@media(max-width: 680px) { body { margin: 0; }.cover { padding: 35px 24px; }main { padding: 12px 20px 30px; }.toolbar { padding: 12px 20px; }h1 { font-size: 28px; }.shot-grid { grid-template-columns: 1fr; }.blank { min-width: 170px; }table { font-size: 11px; } }
@media print { html,body { background: white; }body { margin: 0; max-width: none; box-shadow: none; font-size: 10pt; line-height: 1.38; }.toolbar { display: none; }.cover { min-height: 255mm; padding: 14mm 6mm 8mm; border-top-width: 2mm; break-after: page; }h1 { font-size: 29pt; margin-top: 28mm; }.subtitle { font-size: 17pt; }.cover-fields { font-size: 12pt; margin-top: 20mm; }.cover-date { font-size: 9pt; }main { padding: 0; }section { margin: 0; }h2 { font-size: 15pt; margin-top: 8mm; break-after: avoid; }h3 { font-size: 11pt; break-after: avoid; }p { margin: 2.5mm 0; }.lead { font-size: 10pt; }.table-wrap { overflow: visible; margin: 3mm 0 5mm; }table { font-size: 8pt; line-height: 1.3; }th,td { padding: 2mm; }tr { break-inside: avoid; }.ui-table code { font-size: 7pt; }.badge { font-size: 7.5pt; }.notice { padding: 3mm 4mm; }.note { font-size: 8.5pt; }pre { font-size: 7.5pt; padding: 3mm; break-inside: avoid; }.shot-grid { gap: 4mm; }figure { break-inside: avoid; padding: 2mm; }figure img { height: 78mm; }figcaption { font-size: 7.5pt; }.footer { font-size: 8pt; }a { color: inherit; } }
`;

let body = '<div class="toolbar"><span>ShopKZ / №10 / Оқытушыға арналған қысқаша есеп</span><button onclick="window.print()">Басып шығару / PDF</button></div>';
body += `<header class="cover"><p class="eyebrow">БАҒДАРЛАМАЛЫҚ ҚАМТАМАСЫЗ ЕТУДІ ТЕСТІЛЕУ</p><h1>${esc(c.title)}</h1><p class="subtitle">${esc(c.subtitle)}</p><div class="cover-fields">${c.titleFields.map(field => `<p>${esc(field.label)}: <span class="blank">${esc(field.value)}</span></p>`).join('')}</div><div class="cover-date">${esc(c.sourceDate)}<br>ShopKZ / Node.js / Express / SQLite</div></header><main>`;
body += `<p class="note">${esc(c.audienceNote)}</p>`;
body += section('scope', '1. Мақсат, объект және орта', `<p class="lead">${esc(c.purpose)}</p>${ps(c.objectDescription)}${table(['Құрал / орта','Нақты нұсқа / қолданылуы'],c.environment.map(item=>[esc(item.tool),esc(item.value)]),'environment')}<h3>Негізгі қорытынды</h3>${ps(c.outcome)}`);
body += section('locators', '2. Он нақты UI элементі және locator', `<p>${esc(c.locatorExplanation)}</p>${table(['Элемент','Мақсат және интерфейс күйі','Тұрақты locator'],c.elements.map(item=>[esc(item.name),`${esc(item.purpose)}<br><span class="note">${esc(item.state)}</span>`,`<code>${esc(item.locator)}</code>`]),'ui-table')}`);
body += section('scenarios', '3. Сценарийлер және тест архитектурасы', `${table(['Сценарий','Тексерулер','Тест ID'],c.scenarios.map(item=>[esc(item.name),esc(item.checks),`<code>${esc(item.tests)}</code>`]))}<p class="notice">${esc(c.manualNote)}</p>${ul(c.architecture)}<h3>Автоматтандырылған Login мысалы</h3>${pre(c.examples.login)}<h3>Автоматтандырылған Search мысалы</h3>${pre(c.examples.search)}`);
body += section('results', '4. Нақты нәтижелер және responsive тексеру', `${table(['Тексеру','Passed','Failed','Skipped','Түсіндірме / дәлел'],c.results.map(item=>[esc(item.check),number(item.passed),number(item.failed),number(item.skipped),`${esc(item.status)}<br>${localLink(item.evidence,'Дәлел файлы')}`]),'results-table')}<p class="note">${esc(c.resultsNote)}</p>${table(['Іске қосу','Мақсат','Passed / Failed / Skipped','Түсіндірме'],c.phases.map(item=>[`<code>${esc(item.runId)}</code>`,esc(item.purpose),`${item.passed} / ${item.failed} / ${item.skipped}`,esc(item.note)]))}<h3>Responsive: ${c.responsive.widths.join(', ')} px</h3><p>${esc(c.responsive.actual)}</p><p class="notice">${esc(c.responsive.limitation)}</p>`);
body += section('failures', '5. Failed test, түзету, retest және regression', `${table(['ID / деңгей','Расталған ақау және себеп','Түзету, файл және қайта тексеру'],c.defects.map(item=>[`<b>${esc(item.id)}</b><br>${esc(item.severity)}`,`${esc(item.problem)}<br><span class="note">Себеп: ${esc(item.cause)}</span>`,`${esc(item.fix)}<br><code>${esc(item.files)}</code><br><code>${esc(item.tests)}</code>`]),'defects-table')}<p>${esc(c.analysisNote)}</p>${ul(c.evidenceChain)}`);
body += section('screenshots', '6. Нақты скриншоттар', `<p class="note">Кадрлар сақталған сәтті іске қосулардан алынды; кесілмейді. Толық контекст бастапқы JSON/HTML нәтижесінде берілген.</p><div class="shot-grid">${c.screenshots.map((item,index)=>`<figure><img src="${href(item.path)}" alt="${esc(item.caption)}"><figcaption>${index+1}-сурет. ${esc(item.caption)}<br><code>${esc(item.path)}</code></figcaption></figure>`).join('')}</div>`);
body += section('tasks', '7. Әдістемедегі жиырма тапсырманың орындалуы', `${table(['№','Әдістеменің нақты тапсырмасы','Статус','Файл / тексеру / дәлел'],c.tasks.map(item=>[number(item.id),esc(item.requirement),badge(item.status),esc(item.evidence)]),'tasks-table')}`);
body += section('manual', '8. Manual және automated UI testing салыстыру', `${table(['Бірдей сценарий','Адамның қолмен тексеруі','Автоматты тексеру'],c.manualComparison.map(item=>[esc(item.scenario),esc(item.manual),esc(item.automated)]))}<p>${esc(c.manualComparisonNote)}</p>`);

const addendumExists = fs.existsSync(path.join(lab,'teacher-addendum.html'));
const addendum = addendumExists ? localLink('teacher-addendum.html','Жаңа жеке іске қосу нәтижелерінің қосымшасы') : '<code>teacher-addendum.html</code> жаңа жеке іске қосу нәтижесі болғанда жасалады.';
body += section('pending', '9. Қалған тексерулерді жеке орындау', `${ul(c.pending)}<p>${localLink('HOW_TO_RUN_REMAINING_RU.html','PowerShell бойынша қадамдық орысша нұсқаулық')}</p><p>Қалыпты PowerShell-де жоба түбірінен:</p>${pre('node lab10/tools/run-remaining.cjs --plan\nnode lab10/tools/run-remaining.cjs\n# Қажет болса толық үш қозғалтқыш + API\nnode lab10/tools/run-remaining.cjs --full')}<p class="note">Бірінші команда жоспарды көрсетеді. Келесі командалар нақты орнату мен тестілеуді бастайды; олардың болашақ нәтижелері бұл есепте алдын ала Passed деп берілмейді.</p><p>Адамның manual тексеруі: <code>lab10/start-manual-testing.ps1</code> жеке БД мен жаңа чек-лист көшірмесін дайындайды. Әр жолдың нақты нәтижесін адам өзі толтырады.</p><p>${addendum}</p><p class="notice">Жаңа нәтиже бөлек қосымшада сақталады. 01-before..04-independence тарихы және осы есептегі бастапқы сандар өзгертілмейді.</p>`);
body += section('conclusion', '10. Қорытынды және толық материалдар', `${ps(c.conclusion)}<p>Әдістеменің барлық 20 бақылау сұрағының толық жауабы негізгі есепте берілген; бұл қысқаша нұсқа оларды алмастырмайды.</p><div class="refs">${c.fullMaterialRefs.map(item=>`<p>${localLink(item.path,item.label)}</p>`).join('')}</div><h3>Дереккөздер</h3>${table(['Дереккөз','Қолданылған материал'],c.sources.map(item=>[item.url?`<a href="${esc(item.url)}">${esc(item.title)}</a>`:esc(item.title),esc(item.detail)]))}<p class="footer">Дәлелдер: lab10/logs, lab10/runs, lab10/screenshots. Адамның manual тексеруі орындалмаған; үш Playwright қозғалтқышын тексеру орта шектеуіне байланысты аяқталмаған.</p>`);
body += '</main>';
const html = `<!doctype html><html lang="kk"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>ShopKZ №10 қысқаша есеп</title><style>${css}</style></head><body>${body}</body></html>`;
fs.writeFileSync(path.join(lab,'teacher-report.html'),html,'utf8');
const defense = 'Краткое выступление для защиты практической работы №10\n\n' + c.speechRu.join('\n\n') + '\n\nЧто открыть преподавателю\n1. lab10/teacher-report.html - краткий отчёт.\n2. lab10/report.html или report.pdf - полный отчёт и 20 ответов.\n3. runs/03-regression-all/html-report - исходные результаты.\n4. HOW_TO_RUN_REMAINING_RU.html - порядок оставшихся проверок.\n\nНовые результаты не следует выдавать за выполненные до реального запуска.\n';
fs.writeFileSync(path.join(lab,'TEACHER_DEFENSE_RU.txt'),defense,'utf8');
console.log(JSON.stringify({report:'lab10/teacher-report.html',defense:'lab10/TEACHER_DEFENSE_RU.txt',elements:c.elements.length,tasks:c.tasks.length,defects:c.defects.length,screenshots:c.screenshots.length,historicalReportUnchanged:true,addendumPresent:addendumExists},null,2));
