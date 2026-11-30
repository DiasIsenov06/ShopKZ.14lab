const fs = require('node:fs');
const path = require('node:path');
const lab = path.resolve(__dirname, '..');
const sections = [
  { title: 'Что осталось проверить', paragraphs: [
    'В предыдущем полном запуске 78 записей завершились ошибкой запуска Chromium, Firefox и WebKit. Страницы в этих движках не открылись, поскольку загрузка браузеров была заблокирована EACCES. Это не 78 найденных ошибок магазина.',
    'Уже подтверждены 26 UI-сценариев Microsoft Edge, 12 Playwright API-проверок, 49 Jest-тестов и 8 системных HTTP-проверок. Ручную проверку человеком ещё нужно провести лично.'
  ]},
  { title: '1 Открой обычный PowerShell в папке проекта', paragraphs: [
    'Запускай команды в собственном терминале Windows с доступом к интернету. Все дальнейшие команды выполняются рядом с package.json. Для тестов не требуется отдельно поднимать npm start: Playwright запускает изолированные серверы сам.'
  ], code: String.raw`Set-Location -LiteralPath 'C:\Users\Mecht\OneDrive\Рабочий стол\Айткожа агай\ShopKZ_Modern_Complete\ShopKZ_Modern'
node --version
node -p "require('@playwright/test/package.json').version"` },
  { title: '2 Самый простой повтор оставшихся 78 сценариев', paragraphs: [
    'Команда ниже установит три браузера в lab10/browser-cache, создаст новый run-id и запустит только проекты chromium, firefox и webkit. Старые журналы и пользовательская shopkz.db сохраняются. По текущему составу запланировано 78 сценариев; сколько из них пройдёт, определит реальный запуск.',
    'Если установка завершится ошибкой, скрипт остановится до запуска тестов и напечатает путь журнала. После успешной установки окна не появляются: это headless-режим.'
  ], code: 'node lab10/tools/run-remaining.cjs' },
  { title: '3 Где увидеть результат и показать его преподавателю', paragraphs: [
    'Скрипт печатает имя новой папки вида lab10/runs/05-remaining-<дата>-<код>. В ней results.json содержит исходные результаты, html-report/index.html — отчёт Playwright, teacher-addendum.html — наглядное дополнение на казахском по этому конкретному запуску, teacher-addendum.json — его данные.',
    'В конце терминал печатает готовую команду Open report. Скопируй и выполни именно её, чтобы открыть новый отчёт Playwright. teacher-addendum.html можно открыть двойным щелчком и распечатать через Ctrl+P.',
    'Успех подтверждается фактическими статусами, а не ожидаемым числом. Если появились новые падения, открой конкретный тест, error context, screenshot и trace. Приложение могло обнаружить особенности другого движка — такие падения нужно отдельно разобрать.',
    'Основной report.html сохраняет исторический запуск с 78 ошибками окружения. Новый отчёт его не переписывает. Показывай преподавателю основной отчёт вместе с новым teacher-addendum.html.'
  ]},
  { title: '4 Полная регрессия и наглядная демонстрация', paragraphs: [
    'После успешной установки можно запустить полный стандартный набор: три движка и отдельный API-проект. При неизменном составе это 90 проверок: 78 UI и 12 API. Повторная установка для каждого запуска не нужна.',
    'Для показа движения браузера добавь --headed. Действия в этом режиме всё равно выполняет автоматизация; они не становятся ручной проверкой человека. --plan только показывает план, не устанавливает и не запускает тесты.'
  ], code: String.raw`# Полная регрессия без повторного скачивания браузеров
node lab10/tools/run-remaining.cjs --full --skip-install

# Те же оставшиеся браузерные сценарии с видимыми окнами
node lab10/tools/run-remaining.cjs --skip-install --headed

# Только посмотреть план
node lab10/tools/run-remaining.cjs --plan` },
  { title: '5 Команды вручную без дополнительной обёртки', paragraphs: [
    'Этот вариант нужен, если хочешь отдельно показать установку и выбор проектов. Не выполняй его одновременно с другим E2E-запуском: они используют одни и те же порты 3100–3103.',
    'После выполнения открой HTML-отчёт в папке именно этого run-id. Chromium здесь — проект Playwright, WebKit не называется Safari, а API-проект не считается браузерным.'
  ], code: String.raw`$env:PLAYWRIGHT_BROWSERS_PATH = Join-Path $PWD 'lab10\browser-cache'
Remove-Item Env:LAB10_RUN_ID,Env:LAB10_ACTIVE_RUN,Env:LAB10_PROJECTS,Env:LAB10_EDGE -ErrorAction SilentlyContinue

node node_modules/@playwright/test/cli.js install chromium firefox webkit
if ($LASTEXITCODE -ne 0) { throw 'Установка браузеров не завершилась' }

$env:LAB10_RUN_ID = '05-remaining-' + (Get-Date -Format 'yyyyMMdd-HHmmss-fff')
$env:LAB10_PROJECTS = 'chromium,firefox,webkit'
node lab10/tools/run-command.cjs $env:LAB10_RUN_ID e2e
node lab10/tools/user-run-report.cjs $env:LAB10_RUN_ID
node node_modules/@playwright/test/cli.js show-report "lab10/runs/$env:LAB10_RUN_ID/html-report"

# После закрытия отчёта очистить только переменные этого терминала
Remove-Item Env:LAB10_RUN_ID,Env:LAB10_ACTIVE_RUN,Env:LAB10_PROJECTS,Env:LAB10_EDGE -ErrorAction SilentlyContinue` },
  { title: '6 Если нужна чистая установка npm ci', paragraphs: [
    'Сейчас зависимости уже восстановлены и используются. npm ci нужен для проверки чистой установки или если библиотек нет. Перед ним останови именно запущенный ShopKZ через Ctrl+C в его терминале и закрой текущие тесты. Windows блокирует загруженный better_sqlite3.node.',
    'Если npm ci завершился ошибкой, сначала реши проблему установки. Он пересоздаёт node_modules, поэтому после неудачной установки запуск тестов может быть невозможен. Не останавливай все процессы Node и не удаляй shopkz.db.'
  ], code: String.raw`npm.cmd ci
if ($LASTEXITCODE -ne 0) { throw 'Сначала нужно завершить установку зависимостей' }
node lab10/tools/run-remaining.cjs` },
  { title: '7 Как провести настоящую ручную проверку', paragraphs: [
    'Открой отдельный PowerShell в корне проекта и выполни команду ниже. Она создаст новую папку lab10/manual/<сеанс>, отдельную SQLite и копию manual-checklist.csv. Сервер будет работать на порту 3200, рабочая shopkz.db не используется. Терминал оставь открытым.',
    'Если запуск .ps1 запрещён настройками PowerShell, используй альтернативные команды из следующего раздела. Менять политику безопасности для этого не требуется.'
  ], code: String.raw`.\lab10\start-manual-testing.ps1` },
  { title: '8 Альтернативный запуск ручного стенда', paragraphs: [
    'Эти команды выполняются в отдельном терминале. После Ctrl+C очисти PORT и SHOPKZ_DB_PATH в этом же терминале, прежде чем запускать обычное приложение.'
  ], code: String.raw`$manualId = 'manual-' + (Get-Date -Format 'yyyyMMdd-HHmmss-fff')
$manualFolder = New-Item -ItemType Directory -Path (Join-Path $PWD "lab10/manual/$manualId")
Copy-Item -LiteralPath 'lab10/test-cases.csv' -Destination (Join-Path $manualFolder.FullName 'manual-checklist.csv')
$env:PORT = '3200'
$env:SHOPKZ_DB_PATH = Join-Path $manualFolder.FullName 'shopkz-manual.db'
npm.cmd start

# После остановки сервера клавишами Ctrl+C
Remove-Item Env:PORT,Env:SHOPKZ_DB_PATH -ErrorAction SilentlyContinue` },
  { title: '9 Лично пройди сценарии в браузерах', paragraphs: [
    'Во втором терминале укажи папку браузеров и открывай по одному движку. Это обычные окна: вводи данные и нажимай кнопки самостоятельно. Для каждого движка используй новый email, например manual-chromium-<дата>@test.kz.',
    'Пройди все 26 строк manual-checklist.csv. Основные проверки: успешный вход и неверный пароль; регистрация и повторный email; обязательные поля, неверный email и пробелы в имени; существующий/отсутствующий товар и очистка поиска; каталог, карточка, корзина, Back/Forward; выход и обновление страницы; оформление и отказ учебной карты.',
    'На ширинах 360, 390, 768, 1024 и 1440 px проверяй поиск, кнопки, вход, регистрацию, корзину и фильтры. Отсутствия горизонтального скролла недостаточно: поля и кнопки должны реально работать. Размер можно задавать параметром --viewport-size; для каждого размера закрывай предыдущее окно и открывай новое.',
    'API-кейс MAN-26 проверяется HTTP-запросом к ручному стенду и записывается как API-проверка. Он не доказывает работу UI в браузере.'
  ], code: String.raw`$env:PLAYWRIGHT_BROWSERS_PATH = Join-Path $PWD 'lab10\browser-cache'
node node_modules/@playwright/test/cli.js open --browser chromium http://localhost:3200
node node_modules/@playwright/test/cli.js open --browser firefox http://localhost:3200
node node_modules/@playwright/test/cli.js open --browser webkit http://localhost:3200

# Пример для мобильной ширины
node node_modules/@playwright/test/cli.js open --browser chromium --viewport-size '360,900' http://localhost:3200` },
  { title: '10 Как записать ручные результаты', paragraphs: [
    'В копии CSV заполняй фактический результат и статус после личного выполнения каждой строки. Добавь дату, имя проверяющего, движок, ширину и путь скриншота. Статусы: «Өтті / Passed», «Өтпеді / Failed», «Орындалмаған / Не выполнено». Не меняй исходный чек-лист без реального выполнения.',
    'Сохраняй снимки через Win+Shift+S в подпапку screenshots своего ручного сеанса, например MAN-01-chromium-login.png и MAN-21-webkit-390.png. Не записывай только слово «работает»: укажи, что получилось — например «После выхода и обновления видна кнопка Войти, Профиль отсутствует».',
    'Учебные аккаунты ручной базы: test@shopkz.kz / test1234 и admin@shopkz.kz / admin123. Для учебной оплаты: 4532 0151 1283 0366; для отказа: 4000 0000 0000 0002; срок — будущий месяц/год, CVV 123.'
  ]},
  { title: 'Если появляется ошибка', rows: [
    ['EACCES / ETIMEDOUT при скачивании', 'Установка не завершена. Сохрани журнал, проверь доступ к npm registry/CDN в обычном терминале и повтори установку. До появления бинаров нельзя считать три движка проверенными.'],
    ['EPERM better_sqlite3.node', 'Останови свой ShopKZ и текущие тесты, затем повтори npm ci. Не удаляй пользовательскую БД.'],
    ["Executable doesn't exist", 'Повтори установку всех трёх движков в той же PLAYWRIGHT_BROWSERS_PATH, которая используется при тестировании.'],
    ['Run directory exists', 'Используй новый LAB10_RUN_ID или готовый run-remaining.cjs, который сам создаёт уникальное имя.'],
    ['Порт занят', 'Не запускай два E2E-прогона одновременно. Останови предыдущий собственный запуск; обычное приложение работает на 3000 и отдельно от стендов.'],
    ['Assertion / locator timeout после открытия страницы', 'Это уже фактическое падение проверки. Открой trace и screenshot, сравни ожидаемое и фактическое поведение. Не меняй ожидание только ради зелёного результата.']
  ]},
  { title: 'Что показать преподавателю', paragraphs: [
    'Открой Word-отчёт ShopKZ_Lab10_KZ_All_Screenshots.docx и краткий teacher-report.html. В них есть реальная исходная проверка, исправления, результаты и скриншоты. Все 20 контрольных вопросов также есть в подробном report.html/report.pdf.',
    'Покажи auth-search.spec.js с отдельными Login/Search тестами, затем новый HTML-отчёт и teacher-addendum.html своего прогона. Если ручная проверка выполнена, добавь заполненный CSV и собственные снимки. Пока она не выполнена, оставь честный статус «Не выполнено».',
    'Для устного объяснения подготовлен TEACHER_DEFENSE_RU.txt. В отчётах нельзя заменять прежние 78 ошибок на 78 passed без реального нового JSON.'
  ]}
];
for (const section of sections) if (section.code) section.code = section.code.replace(/\\\\/g, '\\');
const esc = value => String(value).replace(/[&<>"']/g, c => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' })[c]);
const body = sections.map(section => `<section><h2>${esc(section.title)}</h2>${(section.paragraphs || []).map(p => `<p>${esc(p)}</p>`).join('')}${section.code ? `<pre><code>${esc(section.code)}</code></pre>` : ''}${section.rows ? `<table><thead><tr><th>Ошибка</th><th>Действие</th></tr></thead><tbody>${section.rows.map(row => `<tr><td>${esc(row[0])}</td><td>${esc(row[1])}</td></tr>`).join('')}</tbody></table>` : ''}</section>`).join('');
const html = `<!doctype html><html lang="ru"><meta charset="utf-8"><title>ShopKZ — как завершить проверки №10</title><style>body{font:16px/1.55 Arial,sans-serif;max-width:980px;margin:40px auto;padding:0 24px;color:#172d28}h1{font-size:30px}h2{font-size:22px;margin-top:30px}pre{white-space:pre-wrap;overflow-wrap:anywhere;padding:18px;background:#f0f4f0;font:13px/1.5 Consolas,monospace}table{width:100%;border-collapse:collapse}th,td{border:1px solid #cbd7d0;padding:10px;vertical-align:top}th{background:#e9f1eb}a{color:#215b4b}@page{size:A4;margin:16mm}@media print{body{font-size:10pt;max-width:none;margin:0;padding:0}pre{font-size:8pt}h2{break-after:avoid}tr{break-inside:avoid}thead{display:table-header-group}}</style><h1>Как завершить проверки ShopKZ</h1><p>Практическая работа №10. Инструкция для самостоятельного запуска и показа преподавателю.</p><p><a href="teacher-report.html">Краткий отчёт на казахском</a> · <a href="report.html">Подробный отчёт</a></p>${body}<h2>Источники команд</h2><p>Текущие playwright.config.js, package.json и локальная CLI Playwright 1.63.0; официальные <a href="https://playwright.dev/docs/browsers">установка браузеров</a>, <a href="https://playwright.dev/docs/running-tests">запуск проверок</a> и <a href="https://docs.npmjs.com/cli/v11/commands/npm-ci/">npm ci</a>. Проверено 2 ноября 2026 года.</p></html>`;
fs.writeFileSync(path.join(lab, 'HOW_TO_RUN_REMAINING_RU.html'), html);
fs.writeFileSync(path.join(lab, 'HOW_TO_RUN_REMAINING_RU.txt'), 'Как завершить проверки ShopKZ\n\n' + sections.map(section => section.title + '\n\n' + (section.paragraphs || []).join('\n\n') + (section.code ? '\n\n' + section.code : '') + (section.rows ? '\n\n' + section.rows.map(row => row.join(': ')).join('\n\n') : '')).join('\n\n----------------------------------------\n\n'));
console.log('Remaining test guide created. No installation or tests were executed.');
