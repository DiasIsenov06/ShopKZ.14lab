// Build evidence metadata from real Playwright/Jest/system outputs, not expected totals.
const fs = require('node:fs');
const path = require('node:path');
const crypto = require('node:crypto');

const labDir = path.resolve(__dirname, '..');
const projectDir = path.dirname(labDir);
const read = (relative, fallback = null) => {
  const target = path.resolve(labDir, relative);
  return fs.existsSync(target) ? JSON.parse(fs.readFileSync(target, 'utf8').replace(/^\uFEFF/, '')) : fallback;
};
const text = relative => {
  const file = path.resolve(labDir, relative);
  if (!fs.existsSync(file)) return '';
  const buffer = fs.readFileSync(file);
  return buffer.toString(buffer[0] === 0xff && buffer[1] === 0xfe ? 'utf16le' : 'utf8').replace(/^\uFEFF/, '');
};
const relativePath = value => {
  if (!value) return '';
  const target = path.isAbsolute(value) ? value : path.resolve(labDir, value.replace(/^lab10[\\/]/, ''));
  return path.relative(labDir, target).replace(/\\/g, '/');
};
const sha = filename => crypto.createHash('sha256').update(fs.readFileSync(filename)).digest('hex').toUpperCase();
const list = value => Array.isArray(value) ? value : [];
const ansi = value => String(value || '').replace(/\u001b\[[0-9;]*m/g, '');
const browser = read('logs/browser-environment.json', {});
const engineName = name => ({
  api: 'HTTP/API (браузерсіз)',
  msedge: `Microsoft Edge ${browser.version || 'нұсқасы тіркелмеген'} (Chromium)`,
  chromium: 'Playwright Chromium', firefox: 'Playwright Firefox', webkit: 'Playwright WebKit'
})[name] || name;

// Do not publish a partial aggregate while the full regression run is still running.
const regressionFile = path.join(labDir, 'runs', '03-regression-all', 'results.json');
if (!fs.existsSync(regressionFile)) throw new Error('03-regression-all/results.json is not final yet; rerun after Playwright finishes.');

const phaseName = id => ({
  '01-before': 'Түзетуге дейінгі бастапқы тексеру',
  '02-retest': 'Құлаған тексерулердің retest нәтижесі',
  '03-regression-all': 'Толық regression және барлық сұралған қозғалтқышты іске қосу әрекеті',
  '04-independence': 'Checkout decline жеке қайталау: тест ретіне тәуелсіздік'
})[id] || id;

function flatten(report, runId) {
  const entries = [];
  function visit(suite, ancestors = []) {
    const names = suite.title ? ancestors.concat(suite.title) : ancestors;
    for (const spec of suite.specs || []) {
      for (const test of spec.tests || []) {
        const attempts = list(test.results);
        const result = attempts.at(-1) || {};
        const errors = list(result.errors).map(error => ansi(error.message || error.value || error.stack)).filter(Boolean);
        if (!errors.length && result.error) errors.push(ansi(result.error.message || result.error.value));
        const environmentFailure = errors.some(message => /Executable doesn't exist|browserType\.launch:.*(?:executable|browser)|Please run the following command to download new browsers/is.test(message));
        const rawStatus = result.status || (test.status === 'skipped' ? 'skipped' : 'notRun');
        const status = rawStatus === 'passed' ? 'passed' : rawStatus === 'skipped' ? 'skipped' : rawStatus === 'notRun' ? 'notRun' : 'failed';
        entries.push({
          runId, id: spec.id, testId: (spec.title.match(/^(API-VAL-\d+|L10-[A-Z]\d+|E2E-\d+)/) || [])[1] || spec.title,
          title: spec.title, file: spec.file || suite.file, line: spec.line,
          project: test.projectName || 'unknown', engine: engineName(test.projectName || 'unknown'),
          status, rawStatus, playwrightOutcome: test.status, repeatEachIndex: test.repeatEachIndex || 0,
          durationMs: Number.isFinite(result.duration) ? result.duration : null,
          classification: environmentFailure ? 'environment-browser-not-installed' : test.projectName === 'api' ? 'HTTP/API' : status === 'failed' ? 'browser-test-failure' : 'browser-UI',
          browserScenarioExecuted: test.projectName !== 'api' && !environmentFailure && status !== 'skipped' && status !== 'notRun',
          errors: errors.map(message => message.slice(0, 2200)),
          attachments: list(result.attachments).map(attachment => ({ name: attachment.name, contentType: attachment.contentType, path: relativePath(attachment.path) })).filter(attachment => attachment.path)
        });
      }
    }
    for (const nested of suite.suites || []) visit(nested, names);
  }
  visit(report);
  return entries;
}

const count = entries => ({
  passed: entries.filter(entry => entry.status === 'passed').length,
  failed: entries.filter(entry => entry.status === 'failed').length,
  skipped: entries.filter(entry => entry.status === 'skipped').length,
  notRun: entries.filter(entry => entry.status === 'notRun').length,
  environmentFailed: entries.filter(entry => entry.status === 'failed' && entry.classification === 'environment-browser-not-installed').length,
  total: entries.length
});

const runDirectories = fs.readdirSync(path.join(labDir, 'runs'), { withFileTypes: true }).filter(item => item.isDirectory() && /^\d\d-/.test(item.name)).map(item => item.name).sort();
const runs = [];
const allTests = [];
for (const runId of runDirectories) {
  const report = read(`runs/${runId}/results.json`);
  if (!report) continue;
  const tests = flatten(report, runId);
  allTests.push(...tests);
  const projectNames = [...new Set(tests.map(entry => entry.project))];
  runs.push({
    id: runId, phase: phaseName(runId), stats: count(tests),
    startedAt: report.stats && report.stats.startTime,
    durationMs: report.stats && report.stats.duration,
    playwrightStats: report.stats || {},
    projects: projectNames.map(name => ({ name, engine: engineName(name), ...count(tests.filter(entry => entry.project === name)) })),
    report: `runs/${runId}/html-report/index.html`, json: `runs/${runId}/results.json`,
    errors: list(report.errors).map(error => ansi(error.message || error.value)).filter(Boolean)
  });
}

const testsFor = (runId, ids, project) => allTests.filter(test => test.runId === runId && (!project || test.project === project) && ids.some(id => test.testId === id || test.title.startsWith(id)));
const before = ids => testsFor('01-before', ids);
const retest = ids => testsFor('02-retest', ids);
const regression = ids => testsFor('03-regression-all', ids);
const evidenceFor = (runId, ids) => {
  const matched = testsFor(runId, ids);
  if (!matched.length) return [];
  const attachments = matched.flatMap(test => test.attachments).filter(attachment => /trace|error-context/.test(attachment.name));
  return [`runs/${runId}/results.json`, ...attachments.slice(0, 2).map(attachment => attachment.path)];
};
const afterStatus = ids => {
  const after = [...retest(ids), ...regression(ids).filter(test => test.project === 'api' || test.project === 'msedge')];
  return after.length && after.every(test => test.status === 'passed') ? 'Түзетілді; retest және regression өтті' : 'Нақты кейінгі нәтижені қараңыз';
};

const recordedCommands = read('logs/commands.json', []);
const commands = list(recordedCommands).map(command => ({ ...command }));
function appendInstall(label, command, log) {
  if (!fs.existsSync(path.join(labDir, log))) return;
  const raw = text(log);
  const found = [...raw.matchAll(/exitCode\s*=\s*(-?\d+)/g)].at(-1);
  commands.unshift({ label, command, exitCode: found ? Number(found[1]) : null, durationMs: null, log });
}
appendInstall('Playwright WebKit install', 'node node_modules/@playwright/test/cli.js install webkit', 'logs/browser-install-webkit.txt');
appendInstall('Playwright Firefox/WebKit install', 'node node_modules/@playwright/test/cli.js install firefox webkit', 'logs/browser-install-firefox-webkit.txt');
appendInstall('Playwright Chromium install', 'node node_modules/@playwright/test/cli.js install chromium firefox webkit', 'logs/browser-install.txt');
appendInstall('npm ci retry (оқшау npm cache)', 'npm ci', 'logs/npm-ci-retry.txt');
appendInstall('npm ci (бірінші әрекет)', 'npm ci', 'logs/npm-ci.txt');
for (const command of commands) {
  const jest = read(`logs/${command.label}-jest.json`);
  if (jest && Number.isFinite(jest.numTotalTests)) command.testCounts = { passed: jest.numPassedTests, failed: jest.numFailedTests, skipped: jest.numPendingTests, total: jest.numTotalTests, type: 'Jest (unit/integration/acceptance)' };
  const system = read(`logs/${command.label}-system.json`);
  if (Array.isArray(system)) command.testCounts = { passed: system.filter(test => test.status === 'PASSED').length, failed: system.filter(test => test.status === 'FAILED').length, skipped: system.filter(test => test.status === 'SKIPPED').length, total: system.length, type: 'System HTTP/API (браузерсіз)' };
}

const screenshotsDir = path.join(labDir, 'screenshots');
fs.mkdirSync(screenshotsDir, { recursive: true });
const screenshots = [];
function copyScreenshot(test, attachment, filename, caption) {
  if (!test || !attachment) return;
  const origin = path.resolve(labDir, attachment.path);
  if (!fs.existsSync(origin)) return;
  let destination = path.join(screenshotsDir, filename);
  if (fs.existsSync(destination) && sha(destination) !== sha(origin)) destination = path.join(screenshotsDir, filename.replace(/\.png$/, '-' + sha(origin).slice(0, 8) + '.png'));
  if (!fs.existsSync(destination)) fs.copyFileSync(origin, destination);
  screenshots.push({ path: relativePath(destination), caption, runId: test.runId, testId: test.testId, project: test.project, source: attachment.path });
}
for (const [attachmentName, filename, caption] of [
  ['login-success', '03-login-success.png', 'Сәтті Login: нақты Microsoft Edge ішіндегі пайдаланушы күйі.'],
  ['registration-success', '03-registration-success.png', 'Registration: бірегей аккаунтпен тіркелу және жаңартудан кейінгі күй.'],
  ['search-existing', '03-search-existing.png', 'Search: Наушники сұрауы бойынша сәйкес тауар.'],
  ['validation-email-format', '03-validation-email-format.png', 'Form Validation: қате email пішімі қабылданбайды.'],
  ['mobile-360', '03-mobile-360.png', 'Мобильді нұсқа, 360 px: негізгі басқару элементтері.'],
  ['desktop-1440', '03-desktop-1440.png', 'Desktop нұсқа, 1440 px: каталог пен сүзгілер.'],
  ['responsive-registration-360', '03-registration-360.png', '360 px: тіркелу өрістері мен батырмасы экранда қолжетімді.'],
  ['responsive-registration-1440', '03-registration-1440.png', '1440 px: тіркелу формасының desktop күйі.'],
  ['navigation-history', '03-navigation-history-after.png', 'Түзетуден кейін: браузер Back/Forward навигациясы жұмыс істейді.']
]) {
  const test = allTests.find(entry => entry.runId === '03-regression-all' && entry.project === 'msedge' && entry.status === 'passed' && entry.attachments.some(attachment => attachment.name === attachmentName));
  copyScreenshot(test, test && test.attachments.find(attachment => attachment.name === attachmentName), filename, caption);
}
const historyBefore = before(['L10-N02']).find(test => test.project === 'msedge');
copyScreenshot(historyBefore, historyBefore && historyBefore.attachments.find(attachment => attachment.contentType === 'image/png'), '01-navigation-history-before.png', 'Түзетуге дейін: Back/Forward сценарийіндегі нақты қате күйі (L10-N02).');

const defects = [];
function applicationDefect(id, title, ids, severity, steps, expected, actual, cause, fix, files) {
  if (!before(ids).some(test => test.status === 'failed')) return;
  defects.push({ id, type: 'Қолданба дефекті', severity, title, tests: ids, steps, expected, actual, cause, fix: `${fix} Тексерулер: ${ids.join(', ')}.`, files, before: evidenceFor('01-before', ids), after: [...evidenceFor('02-retest', ids).slice(0, 1), ...evidenceFor('03-regression-all', ids).slice(0, 1)], status: afterStatus(ids) });
}
applicationDefect('APP-01', 'Себет саны тексерілмеген: теріс тапсырыс пен қордың жасанды өсуі', ['API-VAL-01', 'API-VAL-02', 'API-VAL-03', 'API-VAL-04', 'API-VAL-05', 'API-VAL-06'], 'Critical',
  ['Жеке тест пайдаланушысын тіркеу.', 'POST /api/cart: p012, qty=-2 (қосымша бөлек тесттерде 1.5, invalid, null); PUT арқылы бөлшек сан жіберу.', 'Теріс себетпен ewallet тапсырысын жіберіп, тапсырыс пен қойма санын тексеру.'],
  'Жарамсыз сан 400 қатесімен қабылданбайды; себет өзгермейді; теріс тапсырыс құрылмайды, қойма қоры өспейді.',
  'Бастапқы іске қосуда теріс/бөлшек сан 200 арқылы сақталды; invalid мәні SQLite қатесіне әкелді; null саны 1 ретінде қабылданды. API-VAL-06 тапсырысы total=-31800 болып сақталып, p012 қоры 11-ден 13-ке өсті.',
  'POST qty||1 және Math.min қолданды, санның бүтіндігі мен таңбасы тексерілмеді; тапсырыста теріс qty stock - qty есебіне жетті.',
  'POST/PUT үшін Number.isSafeInteger және рұқсат етілген сан шегі; тапсырыс алдында себет санын қосымша тексеру. Қалыпты default qty, қор шегі және PUT qty=0 жою әрекеті regression API-VAL-11/12 арқылы сақталды.', ['server.js']);
applicationDefect('APP-02', 'Белгісіз төлем әдісімен тапсырыс қабылданды', ['API-VAL-07'], 'High',
  ['Жеке клиент себетіне p012 қосу.', 'POST /api/orders: payment=unsupported-payment, жарамды мекенжай мен телефон.', 'Жауапты, себет пен қорды салыстыру.'],
  '400 қатесі; себет пен қор өзгермейді.', '200 жауабымен тапсырыс құрылды; қор азайды және себет тазаланды.',
  'Карта тек payment===card кезінде тексерілді, өзге төлемдер үшін allowlist болмады.', 'Тек card және ewallet төлемдеріне рұқсат берілді.', ['server.js']);
applicationDefect('APP-03', 'Картаның мүмкін емес және өтіп кеткен мерзімі қабылданды', ['API-VAL-08'], 'Medium',
  ['Жеке клиенттің себетін дайындау.', 'Жарамды оқу картасымен 99/99, кейін 01/20 мерзімдерін бөлек жіберу.'],
  'Мүмкін емес ай және өткен мерзім 400 арқылы қабылданбайды; тапсырыс құрылмайды.', 'Бастапқы іске қосу жарамсыз мерзімдерге тапсырыс құруға мүмкіндік берді.',
  'Мерзім тек MM/YY regex пішімімен тексерілді; ай аралығы мен ағымдағы ай салыстырылмады.', 'Ай 1..12 аралығында және жыл/ай ағымдағы күннен ерте емес екені тексеріледі.', ['server.js']);
applicationDefect('APP-04', 'Әкімші теріс қойма қалдығын сақтай алды', ['API-VAL-09'], 'Medium',
  ['Тест әкімшісімен кіру.', 'POST /api/admin/products: price=100, stock=-1.', 'Жауапты тексеру; бастапқы қате қабылданса, тек осы тесттің уақытша тауарын жою.'],
  '400 қатесі; жарамсыз тауар құрылмайды.', '200 жауабымен теріс қалдықты уақытша тауар құрылды.',
  'Жаңа тауар endpoint-інде stock санын тексеру болмады.', 'Жаңа және өңделетін тауар үшін ақырлы, бүтін, теріс емес stock валидациясы қосылды.', ['server.js']);
applicationDefect('APP-05', 'Сан емес баға SQLite 500 қатесіне жетті', ['API-VAL-10'], 'Medium',
  ['Тест әкімшісімен кіру; p012 бастапқы мәнін алу.', 'PUT /api/admin/products/p012: price=invalid, қалған өрістер бастапқы мәнде.', 'HTTP жауабын және тауардың өзгермегенін тексеру.'],
  '400 JSON валидация қатесі; тауар өзгермейді.', 'Бастапқы іске қосуда қате баға 500 SQLite қатесіне жетті.',
  'Салыстыру тек price<0 мәнін тексерді; NaN бұл шарттан өтіп, SQLite NOT NULL шектеуіне жетті.', 'Сақтауға дейін Number.isFinite, бүтіндік және теріс емес мән тексеріледі.', ['server.js']);
applicationDefect('APP-06', 'Браузер Back/Forward алдыңғы бет күйін қалпына келтірмеді', ['L10-N02'], 'Medium',
  ['Негізгі бетті ашу; тауар карточкасына, кейін себетке өту.', 'Браузер Back, кейін Forward әрекетін орындау.', 'URL және көрінетін бет тақырыбын тексеру.'],
  'Back карточканы, Forward себетті қалпына келтіреді.', 'Бастапқы L10-N02 алдыңғы карточка күйін қайтара алмады; жаңа беттер тарихта жеке сақталмады.',
  'syncUrl әр навигацияны history.replaceState арқылы сол бір жазбаға жазды; бос hash үй беті ретінде қайта оқылмады.',
  'URL hash өзгергенде history.pushState қолданылады; бос hash үшін home күйі анықталады. L10-N01/N02 және іздеу/жаңарту сценарийлері қайта тексерілді.', ['public/enhancements.js']);

for (const fix of list(read('test-fixes.json', []))) {
  defects.push({ ...fix, type: 'Тест / locator қатесі', severity: 'Medium', title: 'Логотиптің қолжетімді атауын нақтылау (L10-N01)',
    steps: ['Негізгі беттен Каталог, тауар және себет навигациясын орындау.', 'Логотип сілтемесін exact ShopKZ атауымен іздеу.'],
    expected: 'Логотип сілтемесі арқылы негізгі бетке қайту.', actual: 'Браузер қолжетімді атауды Shop KZ деп берді; exact ShopKZ locator тайм-аутпен аяқталды.',
    cause: 'Shop және KZ бөлек HTML элементтерінде орналасқандықтан қолжетімді атауда бос орын бар. Бұл қолданба әрекетінің дефекті емес.',
    fix: 'Header ішіндегі link ролі сақталып, атауы /^Shop\\s*KZ$/i үлгісімен тексеріледі. Бизнес assertions өзгертілген жоқ.',
    before: evidenceFor('01-before', ['L10-N01']), after: ['runs/02-retest/results.json', 'runs/03-regression-all/results.json'], status: afterStatus(['L10-N01'])
  });
}
const originalRun = runs.find(run => run.id === '01-before');
const retestRun = runs.find(run => run.id === '02-retest');
defects.push({ id: 'ENV-01', type: 'Орта / тәуелділіктер', severity: 'Орнатуды шектейді', title: 'npm ci аяқталмады; тәуелділіктер жергілікті архивтен қалпына келтірілді',
  steps: ['npm ci іске қосу.', 'Жүктелген native DLL құлпы жойылған соң оқшау npm cache көмегімен қайта орындау.'],
  expected: 'npm ci lock-файл бойынша тәуелділіктерді орнатады.', actual: 'Бірінші әрекет better_sqlite3.node unlink EPERM қатесімен тоқтады; қайта әрекет npm Exit handler never called және желі EACCES шектеуімен аяқталды.',
  cause: 'Windows файл құлпы және шектеулі желі ортасы.', fix: 'Қолжетімді жергілікті ShopKZ_Modern_Complete.rar архивінен тек node_modules қалпына келтірілді; бұл npm ci сәтті өтті деп көрсетілмейді.',
  files: [], before: ['logs/npm-ci.txt', 'logs/npm-ci-retry.txt'], after: ['logs/offline-dependencies.json', 'logs/npm-ls-stderr.txt'], status: 'Шектеу сақталған; offline қалпына келтіру қолданылды' });
defects.push({ id: 'ENV-02', type: 'Орта / браузер бинарлары', severity: 'Үш қозғалтқыш тексерілмеді', title: 'Playwright браузер жүктемелеріне желілік EACCES; іске қосылатын файл жоқ',
  steps: ['Chromium, Firefox және WebKit үшін playwright install орындау.', 'Толық regression жиынтығында үш жобаны іске қосуға әрекет жасау.'],
  expected: 'Сұралған үш қозғалтқышта UI сценарийлері орындалады.', actual: 'CDN жүктемелері EACCES/Download failure арқылы тоқтады. Толық іске қосуда missing executable қателері бар; тест браузер бетіне жетпеді.',
  cause: 'Қажетті бинарлар орнатылмаған және желілік шектеу жүктеуге мүмкіндік бермеді.', fix: 'Орнатылған Microsoft Edge channel=msedge арқылы бөлек нақты headless UI тексеруі жасалды. Үш қозғалтқышта өтпеген тексерулер сәтті болып саналмайды.',
  files: ['playwright.config.js'], before: ['logs/browser-install.txt', 'logs/browser-install-firefox-webkit.txt', 'logs/browser-install-webkit.txt'], after: ['runs/03-regression-all/results.json', 'logs/browser-environment.json'], status: 'Орта шектеуі сақталған; Edge баламасы бөлек көрсетілген' });
defects.push({ id: 'ENV-03', type: 'Тест ортасы / Windows lifecycle', severity: 'Medium', title: 'Windows-та оқшау test-server аяқталуы тоқтап қалды',
  steps: ['Бастапқы 01-before жиынтығын іске қосу.', 'Тесттер аяқталғаннан кейін сервер teardown аяқталуын бақылау.'],
  expected: 'Тест серверлері жабылып, есептер мен процесс уақтылы аяқталады.', actual: `Бастапқы ${originalRun ? originalRun.stats.total : ''} тесттен кейін Windows teardown аяқталмай қалды; нақты осы тесттің сервер PID-тері тоқтатылған соң есеп жазылды. Playwright duration=${originalRun ? originalRun.durationMs : 'тіркелмеген'} ms.`,
  cause: 'Шектеулі Windows сессиясында Playwright server process-tree тоқтатуы күтілді; бұл пайдаланушы интерфейсінің assertion қатесі емес.',
  fix: `Тек тест серверіне identity endpoint, runId және PID жазбасы қосылды; global-teardown сол сәйкестікпен нақты өз процесін тоқтатады. 02-retest таза аяқталды: ${retestRun ? retestRun.durationMs : 'тіркелмеген'} ms.`,
  files: ['playwright.config.js', 'lab10/tools/test-server.cjs', 'lab10/tools/global-teardown.cjs'], before: ['logs/before-e2e.txt', 'runs/01-before/results.json'], after: ['logs/retest-e2e.txt', 'runs/02-retest/results.json'], status: retestRun && retestRun.stats.failed === 0 ? 'Түзетілді; кейінгі іске қосу таза аяқталды' : 'Кейінгі нәтижені қараңыз' });

const responsive = [];
for (const project of ['msedge', 'chromium', 'firefox', 'webkit']) for (const width of [360, 390, 768, 1024, 1440]) {
  const test = testsFor('03-regression-all', [`L10-R${width}`], project)[0];
  if (!test) continue;
  responsive.push({ width, engine: engineName(project), status: test.status === 'passed' ? 'Passed' : test.classification === 'environment-browser-not-installed' ? 'Орындау мүмкін болмады (Playwright failed)' : test.status,
    details: test.status === 'passed' ? 'Скролл шегі, іздеу әрекеті, себет, кіру/тіркелу өрістері мен батырмалар тексерілді; шағын экранда mobile dialog, кең экранда desktop сүзгісі қолданылды.' : test.classification === 'environment-browser-not-installed' ? 'Браузер іске қосылатын файлы жоқ; UI сценарийінің денесі орындалмады.' : test.errors[0] || 'Нақты JSON нәтижесін қараңыз.',
    evidence: test.attachments.find(attachment => attachment.contentType === 'image/png')?.path || 'runs/03-regression-all/results.json' });
}

const manualMap = {
  'MAN-01': ['L10-A01'], 'MAN-02': ['L10-A02'], 'MAN-03': ['L10-A03'], 'MAN-04': ['L10-A04'],
  'MAN-05': ['L10-A05'], 'MAN-06': ['L10-A06'], 'MAN-07': ['L10-A07'], 'MAN-08': ['L10-A08'], 'MAN-09': ['L10-A09'],
  'MAN-10': ['L10-S01'], 'MAN-11': ['L10-S02'], 'MAN-12': ['L10-S03'],
  'MAN-14': ['L10-N01', 'L10-N02'], 'MAN-15': ['L10-A11'], 'MAN-16': ['guest theme, wishlist, compare and cart survive reload'],
  'MAN-17': ['E2E-01'], 'MAN-18': ['E2E-02'], 'MAN-19': ['L10-R390'], 'MAN-20': ['L10-F01'],
  'MAN-21': ['L10-R360', 'L10-R390', 'L10-R768', 'L10-R1024', 'L10-R1440'],
  'MAN-22': ['L10-R360', 'L10-R390', 'L10-R768', 'L10-R1024', 'L10-R1440'],
  'MAN-26': ['API-VAL-01', 'API-VAL-02', 'API-VAL-03', 'API-VAL-05', 'API-VAL-11', 'API-VAL-12']
};
const caseResults = {};
for (const [caseId, ids] of Object.entries(manualMap)) {
  const project = caseId === 'MAN-26' ? 'api' : 'msedge';
  const matched = testsFor('03-regression-all', ids, project);
  caseResults[caseId] = { status: matched.length && matched.every(test => test.status === 'passed') ? 'Автоматты Passed' : 'Автоматты нәтижені қараңыз', details: `${engineName(project)}: ${ids.join(', ')}; ${matched.filter(test => test.status === 'passed').length}/${matched.length} passed. Адам орындауы бұдан өзгермейді.`, evidence: 'runs/03-regression-all/results.json' };
}
caseResults['MAN-13'] = { status: 'Ішінара; таза бос орын сұрауы орындалмаған', details: 'L10-S01 сұраудың екі шетіндегі бос орындарды, L10-S03 бос жолды тексерді. Тек бос орындардан тұратын сұрауға жеке автоматты сценарий жоқ; MAN-13 толық автоматты Passed деп берілмейді.', evidence: 'runs/03-regression-all/results.json' };
for (const [caseId, project] of [['MAN-23', 'chromium'], ['MAN-24', 'firefox'], ['MAN-25', 'webkit']]) {
  const matched = allTests.filter(test => test.runId === '03-regression-all' && test.project === project);
  const counts = count(matched);
  caseResults[caseId] = { status: counts.environmentFailed ? 'Орындау мүмкін болмады; орта қатесі' : 'Нақты автоматты нәтижені қараңыз', details: `${engineName(project)}: ${counts.passed} passed, ${counts.failed} failed, ${counts.skipped} skipped; ${counts.environmentFailed} missing executable қатесі. UI браузер сценарийі орындалды деп саналмайды.`, evidence: 'runs/03-regression-all/results.json' };
}

const sourceManifest = read('source-before/manifest.json', []);
const changedFiles = list(sourceManifest).filter(entry => {
  const file = path.join(projectDir, entry.path);
  return fs.existsSync(file) && sha(file) !== entry.sha256.toUpperCase();
}).map(entry => entry.path.replace(/\\/g, '/'));
// These edits are independently recorded by the parent; they were outside the initial snapshot list.
for (const name of ['README.md', '.gitignore', 'tests/system/system.test.js']) {
  if (fs.existsSync(path.join(projectDir, name))) changedFiles.push(name);
}
for (const name of fs.readdirSync(path.join(projectDir, 'tests', 'e2e'))) {
  const relative = 'tests/e2e/' + name;
  if (!sourceManifest.some(entry => entry.path.replace(/\\/g, '/') === relative) && /\.[cm]?js$/.test(name)) changedFiles.push(relative);
}
function walkTools(directory) {
  for (const entry of fs.readdirSync(directory, { withFileTypes: true })) {
    if (entry.isDirectory()) walkTools(path.join(directory, entry.name));
    else if (/\.(cjs|js|py|ps1|mjs)$/.test(entry.name)) changedFiles.push(path.relative(projectDir, path.join(directory, entry.name)).replace(/\\/g, '/'));
  }
}
walkTools(path.join(labDir, 'tools'));
for (const name of ['content.json', 'DEFENSE_RU.txt', 'README.md', 'report.html', 'report.pdf', 'test-cases.csv', 'test-cases.json', 'test-fixes.json', 'methodical-text.txt', 'results-summary.json', 'test-results.json', 'source-changes.patch']) {
  if (fs.existsSync(path.join(labDir, name)) || ['results-summary.json', 'test-results.json'].includes(name)) changedFiles.push('lab10/' + name);
}
const finalRun = runs.find(run => run.id === '03-regression-all');
const environmentFailures = finalRun ? finalRun.stats.environmentFailed : 0;
const dbVerification = read('logs/user-db-preservation.json');
const summary = {
  generatedAt: new Date().toISOString(),
  environment: {
    os: 'Windows', node: process.version, npm: '11.6.1', playwright: require('@playwright/test/package.json').version,
    browser: `${engineName('msedge')}; headless=${browser.headless === true}`,
    requestedEngines: 'Chromium / Firefox / WebKit: конфигурацияланған; бинарлар жоқ болғандықтан UI іске қосылмады',
    dbIsolation: 'Жеке runId және browser project үшін lab10/runs/<runId>/databases/<project>.db; негізгі shopkz.db қолданылмайды',
    dbPreservation: dbVerification ? `SHA-256: unchanged=${dbVerification.unchanged}; shopkz.db, WAL және SHM салыстырылды. Толық дәлел: logs/user-db-preservation.json` : 'Қорытынды hash тексеруі бөлек файлға жазылуы тиіс; бұл агрегат оны әзірге растамайды',
    dependencies: 'npm ci сәтті аяқталмаған; node_modules жергілікті RAR архивінен offline қалпына келтірілген',
    dependencyRestore: read('logs/offline-dependencies.json', {})
  },
  commands, runs, defects, screenshots, responsive, caseResults,
  changedFiles: [...new Set(changedFiles)].sort(),
  limitations: [
    'npm ci орнатуы сәтті болған жоқ: EPERM файл құлпы және кейінгі npm/желі EACCES шектеуі жаңа журналдарда сақталған. Тәуелділіктер жергілікті RAR-дан қалпына келтірілді.',
    'npm ls optional fsevents бос/invalid қалдығы бойынша ELSPROBLEMS көрсетті. Бұл Windows-та қолданылмайтын optional пакет; Jest пен қолжетімді Edge/API тексерулерінің нақты нәтижелері бөлек берілген.',
    `Сұралған Playwright Chromium, Firefox және WebKit бинарлары жүктелмеді: толық іске қосуда ${environmentFailures} браузер launch қатесі бар. Олар қолданба дефектілері немесе өткен UI тексерулері ретінде саналмайды.`,
    'Нақты браузерлік UI тексеруі орнатылған Microsoft Edge (Chromium қозғалтқышы) арқылы орындалды. Google Chrome жеке іске қосылған жоқ; Edge нәтижесі сұралған үш қозғалтқыштың толық cross-browser тексеруін алмастырмайды.',
    'Адамның қолмен тексеруі орындалмаған. Барлық 26 manual кейс Орындалмаған статусында; автоматты бақылау жеке бағанда берілген.',
    'Responsive тексерулері viewport эмуляциясын қолданады; нақты телефон/планшет құрылғыларында қолмен тексеру жүргізілген жоқ.',
    'Тек бос орыннан тұратын іздеу сұрауына жеке автоматты сценарий орындалмаған. Екі шеті бос орын және бос жол сценарийлері орындалғанымен, олар MAN-13 толық дәлелі ретінде берілмейді.',
    'CI/CD pipeline, Selenium, жеке Google Chrome және нақты Safari құрылғысы бұл жұмыста іске қосылған жоқ.'
  ]
};

fs.writeFileSync(path.join(labDir, 'test-results.json'), JSON.stringify({ generatedAt: summary.generatedAt, note: 'HTTP/API, нақты Edge UI және іске қосылмаған браузер сценарийлері classification өрісімен ажыратылған.', tests: allTests }, null, 2) + '\n');
fs.writeFileSync(path.join(labDir, 'results-summary.json'), JSON.stringify(summary, null, 2) + '\n');
console.log(JSON.stringify({ runs: runs.map(run => ({ id: run.id, ...run.stats })), defects: defects.length, screenshots: screenshots.length, tests: allTests.length, changedFiles: summary.changedFiles.length }, null, 2));
