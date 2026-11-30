# Практическая работа 11 — запуск ShopKZ с Locust

Команды выполняются в Windows PowerShell из каталога `ShopKZ_Modern`, где находятся `package.json`, `server.js` и папка `lab11`. Приложение и сценарии сохранены вместе с материалами `lab10`. Основной инструмент — настоящий Python Locust. Он создаёт HTTP-запросы и проверяет ответы сервера; время отрисовки страницы, выполнение JavaScript и загрузку всех ресурсов браузера эти измерения не включают.

## 1. Зависимости

Нужны Node.js 22 или новее, npm и Python 3.12. Версии фактической измерительной среды записаны в материалах запусков и отчёте. Нагрузку разрешено направлять только на отдельный локальный экземпляр ShopKZ.

```powershell
node --version
npm.cmd --version
py -3.12 --version
npm.cmd ci --no-audit --no-fund
py -3.12 -m venv lab11\.venv
.\lab11\.venv\Scripts\python.exe -m pip install -r lab11\requirements-lock.txt
.\lab11\.venv\Scripts\python.exe -m locust --version
```

Если требуется повторно разрешить зависимости для другой платформы, используйте `requirements.txt` вместо полного Windows lock-файла. Для воспроизведения измерений предпочтителен lock-файл. Создание виртуального окружения и установка npm-зависимостей нужны один раз. В итоговый ZIP они не включены.

## 2. Изоляция данных и сервера

Основной способ запуска — `lab11/run_suite.py`. Он создаёт отдельный каталог `lab11/runtime/<suite-id>`, тестовую SQLite БД, заранее подготавливает 200 аккаунтов и запускает собственный Node-процесс на `http://127.0.0.1:3111`. Для каждого VU выделяется отдельный аккаунт, HTTP-сессия и корзина. Заказы, регистрация и смена пароля в нагрузке не выполняются.

Для отдельной подготовки без повторного нагрузочного теста используйте `lab11/prepare_environment.py`. Запуск с `--serve` оставляет собственный проверенный сервер работающим; `--stop` штатно останавливает последний подготовленный экземпляр. Команды и результаты проверки описаны в [SAFE_ENVIRONMENT_RU.md](SAFE_ENVIRONMENT_RU.md), актуальные пути и статус — в `safe-environment.json`.

Переменная `SHOPKZ_DB_PATH` действительно используется в `db.js` при создании `better-sqlite3`. Скрипт `seed.cjs` дополнительно проверяет открытый файл через `PRAGMA database_list`. Он откажется работать без явно заданного тестового пути, с именем `shopkz.db` или с БД вне `lab11/runtime`. Пользовательская `shopkz.db` для работы 11 не нужна.

Предварительно освободите тестовый порт. Если он уже занят, runner должен сообщить об этом; не завершайте неизвестный процесс ради освобождения порта.

Для отдельного тестового сервера без нагрузки:

```powershell
.\lab11\.venv\Scripts\python.exe lab11\run_suite.py --server-only
```

Альтернативный ручной способ, в отдельном окне PowerShell:

```powershell
New-Item -ItemType Directory -Force lab11\runtime\manual | Out-Null
$env:SHOPKZ_DB_PATH = Join-Path (Get-Location) 'lab11\runtime\manual\test.sqlite'
$env:LAB11_FIXTURE = Join-Path (Get-Location) 'lab11\runtime\manual\fixture.json'
$env:LAB11_ACCESS_LOG = Join-Path (Get-Location) 'lab11\runtime\manual\server-access.jsonl'
$env:PORT = '3111'
node lab11\seed.cjs
node lab11\test-server.cjs
```

`seed.cjs` создаёт `seed-evidence.json`; проверьте `databasePathVerified: true` и путь `actualDatabaseList`. При ручном запуске журналы можно перенаправить в файлы через `1> ... 2> ...`. Не запускайте второй сервер на том же порту одновременно с runner.

## 3. Автоматические запуски

Все критерии определены до измерений в `lab11/criteria.json` как учебные допущения. Они не являются требованиями заказчика. Параметры конкретного запуска и реальные временные интервалы сохраняются рядом с исходными данными.

Полная ограниченная серия без многочасового endurance:

```powershell
.\lab11\.venv\Scripts\python.exe lab11\run_suite.py
```

Каждый вид проверки отдельно:

```powershell
.\lab11\.venv\Scripts\python.exe lab11\run_suite.py --only smoke
.\lab11\.venv\Scripts\python.exe lab11\run_suite.py --only warmup
.\lab11\.venv\Scripts\python.exe lab11\run_suite.py --only baseline
.\lab11\.venv\Scripts\python.exe lab11\run_suite.py --only load10
.\lab11\.venv\Scripts\python.exe lab11\run_suite.py --only load25
.\lab11\.venv\Scripts\python.exe lab11\run_suite.py --only load50
.\lab11\.venv\Scripts\python.exe lab11\run_suite.py --only load100
.\lab11\.venv\Scripts\python.exe lab11\run_suite.py --only stress
.\lab11\.venv\Scripts\python.exe lab11\run_suite.py --only spike
```

Smoke и прогрев выполняются с 1 VU и длятся по 20 секунд. Baseline и обычные load-запуски — по 100 секунд с отдельным 60-секундным измерительным окном `[30, 90)` секунд. Скорость добавления пользователей во всех фиксированных профилях, включая baseline, — 5 VU/с. Первоначальный вход и разгон отделены от основной таблицы устойчивой нагрузки. Чтобы отдельный smoke, прогрев и основные измерения шли на одном сервере, запускайте полную серию без `--only`. Каждый отдельный вызов runner создаёт свой экземпляр; его первые 30 секунд fixed-профиля не входят в основную таблицу.

Stress длится не более 375 секунд: цели 10 → 25 → 50 → 75 → 100 VU, ступень 75 секунд, скорость добавления 5 VU/с; основное окно ступени — 15–75 секунд относительно её начала. Spike длится 165 секунд: 5 VU на 45 секунд → резкий переход к 100 VU на 60 секунд → возврат к 5 VU на 60 секунд. Окна анализа: 15–45, 45–105 и 110–165 секунд. Для сопоставления смотрите фактическое число активных VU в JSONL и CSV, а не только целевой уровень.

Отдельное решение о восстановлении после spike принимается по последним 30 секундам `[135,165)`: p95 ≤500 мс, Error Rate ≤1%, фактически 5 VU, успешный HTTP-ответ главной страницы и хотя бы один полный цикл просмотра и корзины в одной пользовательской сессии. Основная таблица восстановления `[110,165)` и эта заключительная проверка — разные явно указанные интервалы.

## 4. Ручной запуск Locust

Сначала запустите ручной тестовый сервер по разделу 2. Во втором PowerShell из корня проекта:

```powershell
New-Item -ItemType Directory -Force lab11\runs\manual-load10 | Out-Null
$env:LAB11_FIXTURE = Join-Path (Get-Location) 'lab11\runtime\manual\fixture.json'
$env:LAB11_RAW_PATH = Join-Path (Get-Location) 'lab11\runs\manual-load10\requests.jsonl'
Remove-Item Env:LAB11_PROFILE -ErrorAction SilentlyContinue
.\lab11\.venv\Scripts\python.exe -m locust -f lab11\locustfile.py --host http://127.0.0.1:3111 --headless --users 10 --spawn-rate 5 --run-time 100s --stop-timeout 5 --csv lab11\runs\manual-load10\locust --csv-full-history --html lab11\runs\manual-load10\locust.html
```

Для baseline задайте `--users 1 --spawn-rate 5`; для остальных load-проверок — 25, 50 или 100 пользователей с той же скоростью 5 VU/с. Такие ручные команды не заменяют мониторинг ресурсов и критериев остановки в `run_suite.py`.

Stress и spike используют настоящий `LoadTestShape`; параметры `--users` и `--run-time` им не требуются:

```powershell
$env:LAB11_PROFILE = 'stress' # Для spike замените на 'spike'
$env:LAB11_RAW_PATH = Join-Path (Get-Location) 'lab11\runs\manual-stress-requests.jsonl'
.\lab11\.venv\Scripts\python.exe -m locust -f lab11\locustfile.py --host http://127.0.0.1:3111 --headless --stop-timeout 5 --csv lab11\runs\manual-stress --csv-full-history
Remove-Item Env:LAB11_PROFILE -ErrorAction SilentlyContinue
```

При ручном запуске следите за ресурсами и остановите тест при выполнении условий `criteria.json`. Автоматический runner удобнее для воспроизводимого безопасного выполнения.

## 5. План длительного endurance

Endurance не входит в обычную серию. План: 25 VU, те же сценарии и паузы, 4 часа, сбор CPU/RAM и задержек на всём протяжении. Запуск требует отдельного непрерывного времени на компьютере:

```powershell
.\lab11\.venv\Scripts\python.exe lab11\run_suite.py --only endurance
```

В `LoadTestShape` настройки задаются через `LAB11_ENDURANCE_USERS` (по умолчанию 25) и `LAB11_ENDURANCE_SECONDS` (по умолчанию 14400). Более короткий проверочный запуск формы сценария не является выполненным четырёхчасовым endurance. В отчёте фактический статус отделён от плана.

## 6. Где находятся результаты

- `lab11/runs/` — каталоги запусков: исходные Locust CSV, JSONL отдельных запросов, параметры, stdout/stderr, журналы и ресурсные метрики.
- `lab11/runtime/` — только временные тестовые БД, аккаунты и подтверждение SQLite-пути; БД не включаются в итоговый ZIP.
- `lab11/logs/` — журналы подготовки окружения и регрессионных проверок.
- `lab11/charts/` — графики p95, Throughput, Error Rate, stress/spike и CPU/RAM.
- `lab11/screenshots/` — настоящие снимки браузера и результатов.
- `lab11/report.html` — полный отчёт на казахском языке; открыть браузером.
- `lab11/ShopKZ_Lab11_Report_KZ.docx` — Word-отчёт; PDF находится рядом, если выполнена корректная конвертация.
- `lab11/DEFENSE_RU.md` — объяснение работы для защиты.

Главные значения таблиц рассчитаны по отдельным запросам в заданных окнах. Throughput — число завершённых запросов, делённое на длину окна; Error Rate — доля неуспешных HTTP или семантических проверок. p95 отдельных запусков не усредняется. Точный алгоритм перцентилей и интервалы приведены в отчёте и скрипте анализа.

Измерения `server_cpu_pct_one_core`, `server_rss_mib` и системной свободной RAM относятся к настоящему Node-процессу и ОС. В Windows исходные поля `load_cpu_pct_one_core` и `load_rss_mib` измеряют только тонкий venv launcher, поэтому не трактуются как ресурсы всего Locust и исключены из основного ресурсного графика. Для фактического дерева процессов генератора используется отдельный `generator-process-tree.jsonl`, если он собран. Его baseline-покрытие начинается позднее; покрытие каждого окна и пригодные CPU-образцы перечислены в `summary.json`. Исходные поля и ограничение сохранены для проверки.

Повторно построить таблицы и графики по уже сохранённым данным, без новой нагрузки:

```powershell
.\lab11\.venv\Scripts\python.exe lab11\tools\analyze_results.py --suite lab11\runs\<suite-id>
```

Замените `<suite-id>` именем нужного каталога. Без `--suite` выбирается самый новый завершённый каталог результатов, включая безопасно прерванную серию; её незавершённый статус останется в отчёте. Выходы анализа: `lab11/summary.json`, `tables.csv`, `tables.json`, `timeline.csv`, `endpoint-summary.csv`, `resources.csv` и графики в `charts/`. Скрипт не подставляет данные отсутствующих уровней; 5-секундные p95 на графиках времени заново вычисляются из индивидуальных запросов каждого окна.

Если отдельный профиль выполнен позднее на свежем изолированном сервере, его можно добавить, сохранив происхождение каждого результата:

```powershell
.\lab11\.venv\Scripts\python.exe lab11\tools\analyze_results.py --suite lab11\runs\<основная-серия> --supplement-suite lab11\runs\<отдельная-серия>
```

Флаг `--supplement-suite` допускает несколько дополнительных каталогов. Идентификаторы запусков должны различаться, критерии должны совпадать. Скрипт не заменяет прерванный stress успешным другим запуском и не меняет его исходные флаги. Основное описание среды остаётся от основной серии; среда и каталог каждого профиля записываются в `run_provenance`.

Пауза между соседними действиями — случайные 0,3–0,8 секунды; между задачами — 1–2 секунды. Веса задач просмотра и корзины — 4:1. Все операции основной таблицы выполняют те же смысловые проверки: ответ 200 с полем `error`, пустым поиском или неверной корзиной считается ошибкой.

## 7. Корректная остановка

В окне автоматического runner нажмите `Ctrl+C` один раз и дождитесь завершения обработчика очистки. Он останавливает только созданные этим запуском процессы Locust и тестового сервера. Не применяйте `taskkill /IM node.exe`, `Stop-Process -Name node` или завершение всех Python-процессов: они затронут постороннюю работу.

При ручном запуске сначала нажмите `Ctrl+C` в окне Locust, затем `Ctrl+C` в окне принадлежащего вам тестового сервера. Не удаляйте SQLite-файлы работающего процесса. Пользовательская `shopkz.db` никогда не нужна для очистки работы 11.

## 8. Итоговый архив

После завершения запусков и подготовки отчётов:

```powershell
.\lab11\.venv\Scripts\python.exe lab11\tools\package_project.py
```

Архив создаётся на уровень выше проекта: `ShopKZ_Lab11_Complete.zip`. Повторная замена уже созданного архива требует флага `--overwrite`. Скрипт сохраняет отчёты, исходный код, сценарии, сырые результаты и материалы lab10; исключает `node_modules`, Python-окружения, кэши, секреты, пользовательские и тестовые SQLite БД. Состав, причины исключений и результат проверки ZIP записываются в `lab11/archive-manifest.json` и `lab11/archive-validation.json`.

Для повторной проверки распакуйте ZIP в новый каталог, выполните установку зависимостей из раздела 1 и запустите runner. Исходные результаты предыдущего запуска сохраняйте отдельно для сравнения.

## 9. Повторная сборка отчёта и дополнительные проверки

После остановки всех измерений можно проверить сценарии и изоляцию данных:

```powershell
npm.cmd run check
node lab11\tools\verify-isolation.cjs
node lab11\tools\verify-api.cjs
.\lab11\.venv\Scripts\python.exe lab11\tools\verify-process-cleanup.py
```

Функциональная проверка Supertest и проверка завершения процессов не являются нагрузочными измерениями. Их журналы находятся в `lab11/logs`.

В этой работе основная серия находится в `lab11/runs/20261109T134528Z`. Она содержит baseline, load и стресс, который остановила защита при свободной RAM 994 MiB. Spike выполнен отдельно в `lab11/runs/20261109T140051Z`; нельзя выдавать неполную ступень stress 75 VU за полную 60-секундную. Для объединения исходных данных:

```powershell
.\lab11\.venv\Scripts\python.exe lab11\tools\analyze_results.py --suite lab11\runs\20261109T134528Z --supplement-suite lab11\runs\20261109T140051Z
```

Для новых запусков подставьте их собственные каталоги. Отдельные среды, параметры и пути каждого запуска сохраняются в итоговом JSON. В `lab11/tools/wait_and_run.py` есть дополнительный стартовый запас RAM 1280 MiB; неизменный порог остановки — 1024 MiB.

Зависимости сборки документов перечислены в `requirements-report.txt`. Их можно установить в отдельное окружение, чтобы не менять измерительные зависимости Locust:

```powershell
py -3.12 -m venv lab11\.venv-report
.\lab11\.venv-report\Scripts\python.exe -m pip install -r lab11\requirements-report.txt
.\lab11\.venv-report\Scripts\python.exe lab11\tools\build_report.py
.\lab11\.venv-report\Scripts\python.exe lab11\tools\build_pdf_fallback.py
```

Воспроизведение скриншотов требует установленного Microsoft Edge и `npm ci`:

```powershell
node lab11\tools\capture-evidence.cjs
node lab11\tools\capture-report-tables.cjs
```

Снимки создаются после окончания нагрузки. Первый скрипт запускает собственный экземпляр на 127.0.0.1:3112 с новой тестовой БД и затем закрывает только его. Второй открывает сохранённые HTML-отчёты Locust. При сборке отчёта после новых скриншотов ещё раз запустите `build_report.py`.

В текущей среде автоматический рендер Word недоступен; DOCX проверяется структурно, PDF создаётся отдельно из того же содержимого через ReportLab и визуально проверяется. Это не конвертация DOCX в PDF. В обычной Windows-сессии с доступной Word COM можно попробовать `powershell -NoProfile -File lab11\tools\export_word.ps1`; скрипт создаёт свой скрытый экземпляр Word и не использует открытый документ пользователя.

График диагностики массового входа для задания 19 воспроизводится после основного анализа командами:

```powershell
.\lab11\.venv\Scripts\python.exe lab11\tools\analyze_bottleneck.py
.\lab11\.venv\Scripts\python.exe lab11\tools\build_bottleneck_chart.py
```

Эти команды читают сохранённые исходные измерения и не создают HTTP-нагрузку. Источники и хеши восьми PNG записаны в performance-charts-verification.json; временные окна диагностического графика не объединяются в общий p95.
