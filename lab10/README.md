# Практическая работа №10: ShopKZ

Откройте `report.html` в браузере, `report.pdf` для печати, `test-cases.csv` для ручной проверки и `DEFENSE_RU.txt` для защиты. Отчёт написан на казахском. Методичка прочитана: `downloadPdfUmkd.pdf`, страницы 48–50; точные 20 заданий и 20 вопросов включены в отчёт. Извлечённый раздел: `methodical-practice10.txt`, сведения об источнике: `methodical-source.json`.

Все команды ниже выполняются в **корне проекта**, рядом с `package.json`, в Windows PowerShell. В текущем рабочем каталоге это папка `ShopKZ_Modern`; в итоговом ZIP это `ShopKZ_Lab10`.

## Установка и приложение

Требуется Node.js >=22. Закройте ранее запущенный экземпляр этого проекта перед `npm ci`: Windows блокирует загруженный модуль `better_sqlite3.node`.

```powershell
npm.cmd ci
$env:PLAYWRIGHT_BROWSERS_PATH = Join-Path $PWD 'lab10\browser-cache'
npx.cmd playwright install chromium firefox webkit
npm.cmd start
```

Приложение: <http://localhost:3000>. Остановка: Ctrl+C. Рабочая `shopkz.db` не включена в архив; при первом запуске создаётся учебная БД.

Учебные аккаунты: покупатель `test@shopkz.kz` / `test1234`; администратор `admin@shopkz.kz` / `admin123`. Платежи демонстрационные. Используются только тестовые реквизиты.

В этой сессии `npm ci` был **выполнен, но не завершился успешно**: сначала EPERM из-за работающего сервера, затем EACCES/ETIMEDOUT сети. Зависимости восстановлены офлайн только из `node_modules` локального `ShopKZ_Modern_Complete.rar`, исходники и БД из архива не переносились. `logs/offline-dependencies.json` фиксирует источник и SHA-256. Браузеры Chromium, Firefox, WebKit скачать не удалось из-за `connect EACCES`; отдельно проверялся реально установленный Microsoft Edge (движок Chromium). Это не отдельные запуски Google Chrome или стандартного Playwright Chromium.

## Обязательные проверки

```powershell
npm.cmd run check
npm.cmd test
$env:SHOPKZ_SYSTEM_RESULTS = Join-Path $PWD ('lab10\logs\system-' + (Get-Date -Format 'yyyyMMdd-HHmmss-fff') + '.json')
npm.cmd run test:system
Remove-Item Env:SHOPKZ_SYSTEM_RESULTS -ErrorAction SilentlyContinue
npm.cmd run test:e2e
```

По умолчанию E2E запускает проекты `chromium`, `firefox`, `webkit` и отдельный проект `api`. Последний использует только HTTP-запросы, не запускает браузер и не считается UI-проверкой.

Для записи консоли, exit code, времени и результатов используйте обёртку. Она исполняет те же npm scripts и отказывается перезаписывать существующий лог:

```powershell
$stamp = Get-Date -Format 'yyyyMMdd-HHmmss-fff'
node lab10/tools/run-command.cjs "$stamp-check" check
node lab10/tools/run-command.cjs "$stamp-jest" jest
node lab10/tools/run-command.cjs "$stamp-system" system
$env:LAB10_RUN_ID = "$stamp-e2e"
node lab10/tools/run-command.cjs "$stamp-e2e" e2e
Remove-Item Env:LAB10_RUN_ID -ErrorAction SilentlyContinue
```

Каждый запуск получает новую папку `lab10/runs/<run-id>` и новые базы для каждого проекта. Тестовые серверы занимают порты 3100 (Chromium), 3101 (Firefox), 3102 (WebKit), 3103 (API) и дополнительно 3104 (Edge). На этих портах не должно быть сторонних серверов: `reuseExistingServer: false`. `shopkz.db` не используется. У каждого изменяющего данные сценария свой UUID email; checkout-тесты независимы. `workers: 1` исключает гонки остатков внутри проекта, а отдельные БД исключают влияние браузерных проектов друг на друга.

## Microsoft Edge и отдельные сценарии

Дополнительный проект требует установленного Microsoft Edge:

```powershell
$env:LAB10_EDGE = '1'
$env:LAB10_PROJECTS = 'msedge,api'
npm.cmd run test:e2e

# Только повторная проверка навигации и API-валидации
npm.cmd run test:e2e -- --grep 'API-VAL|L10-N01|L10-N02'

# Второй checkout отдельно и дважды, без аккаунта первого сценария
$env:LAB10_PROJECTS = 'msedge'
npm.cmd run test:e2e -- --grep 'E2E-02' --repeat-each=2

# Вернуться к обычным трём движкам и API
Remove-Item Env:LAB10_PROJECTS -ErrorAction SilentlyContinue
Remove-Item Env:LAB10_EDGE -ErrorAction SilentlyContinue
```

Если `LAB10_RUN_ID` задан вручную, меняйте его перед каждым запуском. Повторное использование существующей папки запрещено для сохранения доказательств.

Тестовый `test-server.cjs` использует тот же Express и `server.js`. Отдельный lifecycle endpoint есть только у тестового процесса. `global-teardown.cjs` сверяет PID, run-id и путь тестовой БД и останавливает только свой сервер. Это устраняет подтверждённое зависание Windows `taskkill /T` при завершении стандартного `webServer` в ограниченной среде. Основное приложение этот endpoint не имеет.

## Чтение доказательств

В каждом `runs/<run-id>`:

- `results.json` — исходный JSON Playwright с фактическими статусами и длительностями;
- `results.xml` — JUnit;
- `html-report/index.html` — HTML-отчёт Playwright;
- `test-results` — скриншоты, error context и trace; успешные ключевые скриншоты прикреплены к тестам;
- `databases` — отдельные локальные тестовые БД, исключённые из итогового ZIP.

```powershell
npx.cmd playwright show-report lab10/runs/03-regression-all/html-report
# Подставьте конкретный trace.zip из папки упавшего теста:
npx.cmd playwright show-trace 'lab10/runs/<run-id>/test-results/<test>/trace.zip'
```

`01-before` содержит реальные исходные падения; `02-retest` — повторную проверку исправленных мест; `03-regression-all` — полный прогон; `04-independence` — отдельный повтор checkout-отказа, если выполнен. Итоговые количества берутся из этих JSON, а не из старой `verification`.

Точный итог и список ограничений: `results-summary.json`. Ошибки запуска отсутствующих браузерных executable не являются обнаруженными дефектами магазина. Они остаются failed в исходном Playwright отчёте и отдельно объясняются в основном отчёте.

Ручные кейсы человека имеют статус **Орындалмаған / Не выполнено**, даже когда соответствующая автоматизация прошла. Время ручной проверки не измерялось. Responsive-проверки меняют viewport на 360, 390, 768, 1024 и 1440 px; это не испытание на физических устройствах.

## Пересборка отчёта

```powershell
node lab10/tools/summarize.cjs
npm.cmd run lab10:report
```

Генератор HTML требует только Node.js и локальные результаты. Для PDF дополнительно нужны Python, `reportlab`, `pypdf`, `Pillow` и Windows Arial. В использованной среде они доступны в комплектном runtime; при самостоятельном запуске установите их в своё окружение:

```powershell
py -m pip install reportlab pypdf Pillow
py lab10/tools/build_pdf.py
```

Скрипт PDF не исполняет тесты. Команда упаковки: `py lab10/tools/package_project.py`; она исключает `node_modules`, SQLite, `.env`, `.git`, кэши и прежние доказательства `verification` и проверяет состав архива. Текущая версия отчёта и ZIP уже подготовлены, их не нужно пересобирать для чтения.

Точные команды создания PDF и ZIP в текущем окружении с установленными библиотеками:

```powershell
$PythonExe = 'C:\Users\Mecht\.cache\codex-runtimes\codex-primary-runtime\dependencies\python\python.exe'
& $PythonExe -s lab10/tools/build_pdf.py
& $PythonExe -s lab10/tools/package_project.py
```
