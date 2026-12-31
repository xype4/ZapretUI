# Zapret GUI — краткая шпаргалка для агента

GUI-оболочка (Python 3.13 + CustomTkinter) для Zapret `Flowseal/zapret-discord-youtube`
(обход DPI: `winws2.exe` + WinDivert) и локального MTProto-прокси TgWsProxy
(`Flowseal/tg-ws-proxy`). Код: `C:\Users\user\Desktop\Zapret` (git, remote
`https://github.com/xype4/ZapretUI`, ветка `main`).
**Ничего не коммитить и не пушить без явной просьбы пользователя.**
Полные заметки: `C:\Users\user\Documents\Проект по умолчанию\ZAPRET_NOTES.md`.

## Запуск

- cwd: `C:\Users\user\Desktop\Zapret`; команда: `.venv\Scripts\python.exe app.py`.
- Зависимости venv: `customtkinter 6.0.0`, `requests 2.34.2`, `pystray 0.19.5`,
  `Pillow 13.0.0`, `six 1.17.0` (+certifi, charset_normalizer, idna, urllib3, darkdetect,
  packaging, pyinstaller 6.22.3); зафиксированы в `requirements.txt`.
- Лог приложения пишется в `%APPDATA%\ZapretGUI\data\zapretgui.log` (ротация 1 МБ × 3,
  `core/app_log.py`, вызывается `setup_logging()` в `app.py`; ошибки Tk-колбэков логируются
  через `report_callback_exception`). Логи winws2/проверки по-прежнему только в UI.
- Тесты: `pytest` (`requirements-dev.txt`), конфиг `pytest.ini` (`testpaths = tests`,
  маркеры `ui`/`slow`), запуск `.venv\Scripts\python.exe -m pytest` (быстро без тяжёлых:
  `-m "not slow and not ui"`). `tests/` в репозитории: `test_controllers.py`,
  `test_strategy_check.py`, `test_telegram_proxy.py` (реальный старт/стоп — `slow`, пропускается
  если TgWsProxy уже запущен/порт занят), `test_main_window.py` (UI smoke, `ui`).
  Для запуска двойным кликом — `run_tests.bat` (CRLF, `chcp 65001`, передаёт аргументы в pytest:
  `run_tests.bat -m "not slow and not ui"`).

## Структура

- `app.py` — точка входа: `setup_logging()`, одноэкземплярность (`core/single_instance.py`,
  сокет `127.0.0.1:47821`), настройка CTk (dark/blue), окно 600×400 «Zapret GUI», иконка
  (`assets/icon.ico`, `iconbitmap`, AppUserModelID `ZapretGUI`), `MainWindow(app, get_zapret_dir())`,
  `window.start_tray()`. При `--launch-hidden <exe> <args...>` работает как скрытый лаунчер
  `core/hidden_launcher.py` (проверка одноэкземплярности не выполняется).
- `assets/icon.png`, `assets/icon.ico` — иконка: синий скруглённый квадрат с белой руной Альгиз
  (`ᛉ`, читается как «з»; рисуется геометрически `_draw_algiz` в `ui/widgets/icon.py`), без точки
  (градиент `COLOR_ICON_TOP`→`COLOR_ICON_BOTTOM`, `render_app_icon`). Статусные иконки трея/меню —
  `make_status_icon(running)` (красная точка — не запущено, зелёная — запущено).
- `core/` — внутренняя логика (без Tkinter):
  - `core/app_log.py` — `setup_logging(level, path=None)`, `get_logger(name)`, `get_log_path()`
    (`%APPDATA%\ZapretGUI\data\zapretgui.log`, `RotatingFileHandler`).
  - `core/models.py` — явные модели состояний: `RunState` (STOPPED/STARTING/RUNNING/STOPPING),
    `RunSnapshot`, `UpdateState` (IDLE/CHECKING/UP_TO_DATE/UPDATE_AVAILABLE/UPDATING),
    `UpdateInfo`, `UpdateSnapshot`.
  - `core/config.py` — пути в `%APPDATA%\ZapretGUI` (`zapret\`, `data\settings.json`),
    `get_appdata_dir`, `get_zapret_dir`, `get_data_dir`, `get_last_choice`, `set_last_choice`,
    `load/save_settings` (ошибки чтения логируются); `get_check_services()` /
    `set_check_services(dict)` (ключ `check_services`); `get_run_toggles()` / `set_run_toggles(dict)`
    (ключ `run_toggles`: `{"zapret": bool, "tgws": bool}`, по умолчанию оба True).
  - `core/strategies.py` — `StrategyRepository(zapret_dir)`: `find_bats()` (`general*.bat`),
    `group_bats` (General / General Fake / General Simple), `categorize`, `path`, `exists`.
  - `core/single_instance.py` — `SingleInstance` на `127.0.0.1:47821`: `acquire()` (False если уже
    запущено, шлёт `show`), `start()`, `close()`.
  - `core/runner.py` — `ZapretRunner(zapret_dir, strategies, debug_log_path=None)`: `launch(name)` —
    временная копия bat `_zapret_hidden_*.bat` (заменяет `start "..." /min "%BIN%winws2.exe"` на
    `core/hidden_launcher.py`, у frozen-exe — `"<exe>" --launch-hidden ...`), запуск через
    `cmd.exe /c` с `CREATE_NO_WINDOW`; `hidden_launcher.py` поднимает `winws2.exe` скрыто через
    `ShellExecuteW("runas", ..., SW_HIDE)` и добавляет `--debug=@<файл>` при `debug_log_path`
    (`debug_log_serial`); `stop()` — `TerminateProcess`, при отказе — elevated `taskkill /F /T /IM
    winws2.exe` через `ShellExecuteExW("runas")`, проверка результата по процессам (иначе
    `RuntimeError`); `status()`, `is_running()`, `running_pids()` (`CreateToolhelp32Snapshot`).
  - `core/updater.py` — `Updater(zapret_dir)`: `check()` → `(available, latest, local)`
    (raw GitHub + `.service\version.txt`/рекурсивно `version.txt`/`LOCAL_VERSION` из `service.bat`),
    `download_and_extract(progress_cb, stage_cb)` — zip с GitHub, распаковка и копирование поверх
    с сохранением `lists\*-user.txt` (сохраняются `list-general-user.txt`, `list-exclude-user.txt`,
    `ipset-exclude-user.txt`).
  - `core/telegram_proxy.py` — `TgWsProxyManager(base_dir=None)` (по умолчанию
    `%APPDATA%\ZapretGUI\tgws`): `is_downloaded()`, `get_local_version()` (`version.txt` рядом с exe),
    `get_latest_version()` (GitHub API, fallback — редирект `/releases/latest`), `check_update()` →
    `(available, latest, local)`, `download(progress_cb)` (`requests` с прогрессом, при сбое —
    системный `curl.exe`, `.part` + `os.replace`, сохраняет `version.txt`), `start()` —
    `TgWsProxy_windows.exe --portable` с `CREATE_NO_WINDOW` и маркером `.first_run_done_mtproto`,
    `stop()` — `taskkill /F /T /PID` + добивание оставшихся, `is_running()`, `owns_process()`,
    `get_proxy_config()` → `(port, secret)`, `get_proxy_url()` →
    `tg://proxy?server=127.0.0.1&port=<port>&secret=dd<secret>`. TgWsProxy — локальный MTProto-прокси
    (127.0.0.1:1443), туннелирующий через WebSocket (`kws*.web.telegram.org`) и доступный IP
    `149.154.167.220`; его данные — в `TgWsProxy_data`.
  - `core/components.py` — адаптеры компонентов: `RunError`, `ZapretRunComponent`,
    `TgwsRunComponent` (`is_installed`, `is_running`, `can_start`, `start`, `stop`);
    `ZapretUpdateComponent`, `TgwsUpdateComponent` (`is_installed`, `is_running`, `check_update`,
    `update(text_cb)` с остановкой перед обновлением и токеном перезапуска,
    `consume_restart_token`, `restart_after_update`; `ok_text`/`update_text`/`initial_update_text`).
  - `core/run_controller.py` — `RunController`: единая машина состояний запуска/остановки;
    `snapshot()` (`RunSnapshot`: состояние, running по компонентам, can_start, busy_text,
    switches, startable), `apply_toggles`, `refresh_running`, `toggle`,
    `start_components(keys)` (в обход переключателей — для перезапуска после обновления), `stop_all`,
    анимация «Запуск.»/«Запуск..»/«Запуск...» по `schedule`, таймаут `timeout_ms`, ошибки/таймауты
    через `on_error`/`on_warning`, остановка в фоновом потоке; `shutdown()`.
  - `core/update_controller.py` — `UpdateController`: универсальная проверка/установка обновления
    компонента в фоне; `snapshot()` (`UpdateSnapshot`), `check_async` (если не установлен — сеть не
    дёргается), `update_async` (текст прогресса через `component.update(text_cb)`), состояние
    `UPDATING`, ошибка откатывает состояние, перезапуск по токену после успеха/ошибки, `on_updated`;
    `shutdown()`.
  - `core/strategy_check_controller.py` — `StrategyCheckController`: запуск `StrategyChecker` в
    фоне, `start(services)`, `cancel()`, `is_running`, доставка `on_log`/`on_progress`/`on_finished`
    через `dispatch` в UI-поток, `shutdown()`.
  - `core/telegram_launcher.py` — `TelegramLauncher`: открывает `tg://`-ссылку через `webbrowser.open`;
    если `Telegram.exe` уже запущен — сразу, иначе запускает, ждёт процесс и через ~1.5 с повторяет
    ссылку (холодный старт Telegram может проигнорировать URL), при неудаче — fallback-колбэк
    (буфер обмена + сообщение).
  - `core/strategy_check.py` — `Target`, `TargetOutcome`, `StrategyCheckResult`, `ServiceRegistry`,
    `TargetsRepository` (`utils\targets.txt` или `DEFAULT_TARGETS`), `ResultFormatter`,
    `StrategyChecker(zapret_dir, runner=None, strategies=None, max_workers=24, check_timeout=15.0)`.
    Для каждого `general*.bat`: `ZapretRunner` (с `NO_UPDATE_CHECK=1`), ожидание `winws2.exe`,
    параллельные проверки целей (`curl` HTTP1.1/TLS1.2/TLS1.3 + `ping`; для `PING:ip` — только ping),
    жёсткий лимит `check_timeout` на стратегию (`_NonBlockingPool` не ждёт зависших потоков,
    исключения `ERROR`/`Timeout`, строка «Превышено время проверки стратегии»), остановка стратегии.
    `run(cancel_event, services, on_log, on_progress)` — лог в `log_text`/`on_log` (итоги, лучшая
    стратегия), прогресс `(strategy, target, result, done, total)`; при первой подходящей стратегии
    остановка и `found_strategy`; `results` — список `StrategyCheckResult`, `_results` — совместимый
    список dict; `cancelled`; ошибки логируются.
- `ui/` — слой интерфейса (4 файла интерфейса + тема + виджеты):
  - `ui/theme.py` — **единое место для цветов, шрифтов, размеров и иконок**: `COLOR_*`, `FONT_*`
    (путь к `segoeuib.ttf`), размеры окна/сайдбара/кнопок/меню, глифы вкладок `ICON_TAB_*`,
    `WINDOW_*`, `APPEARANCE_MODE`, `COLOR_THEME`, `APP_USER_MODEL_ID`. В остальных `.py` только
    `theme.*`, неиспользуемые константы удаляются.
  - `ui/main_window.py` — `MainWindow`: теперь в основном связка/представление — тулбар `sidebar`
    (вкладки `strategies`/`search`/`logs`, внизу кнопка-папка `\uED25` над кнопкой информации,
    открывает `%APPDATA%\ZapretGUI` через `_open_appdata_folder`) и `InfoTooltip`; при старте
    создаёт компоненты и контроллеры (`RunController`, два `UpdateController`, 
    `StrategyCheckController`, `TelegramLauncher`), подключает колбэки, вызывает
    `refresh_running`/`check_async`, опрашивает состояние раз в секунду (`_poll_running`) и лог
    winws2 каждые 200 мс (`_poll_winws_log`, `%TEMP%\zapret_gui_winws_<pid>.log`). Рендер по
    снапшотам: `_on_run_change`/`_render_run_button` (кнопка запуска, переключатели, «Открыть в
    Telegram», трей), `_on_update_change`/`_render_update_button` (кнопки «Обновить Zapret»/
    «Обновить TgWsProxy»/актуальные зелёные), `_restart_zapret_after_update`/
    `_restart_tgws_after_update`, `_toggle_run` (защита от запуска во время обновления/занятости),
    `_toggle_strategy_check`, `_open_in_telegram` (через `TelegramLauncher`), `_tray_menu_state`,
    `_final_close` (shutdown контроллеров, остановка runner/TgWsProxy, удаление временного лога).
    Ошибки — `_show_error`/`_show_warning` + лог.
  - `ui/strategies_tab.py` — `StrategiesTab`: главная вкладка из двух колонок (разделитель
    `COLOR_SEPARATOR`), без заголовков/статусов: строка 0 — кнопки обновления 218×36 слева Zapret
    (красная «Обновить Zapret» или зелёная неактивная «Zapret актуален»), справа TgWsProxy (красная
    «Обновить TgWsProxy»/«Скачивание... N%» или зелёная неактивная «TgWsProxy актуален»); строка 1 —
    кнопка выбора стратегии (`NestedDropdown`, 218 px; `set_strategy_enabled` отключает, если Zapret
    не установлен) и справа кнопка «Открыть в Telegram» (активна при запущенном TgWsProxy); строка 2
    — переключатели «Запускать Zapret»/«Запускать TgWsProxy» (`apply_switch_availability` отключает
    и сбрасывает недоступный); внизу (`side="bottom"`) разделитель и единая кнопка
    «Запустить»/«Остановить» 286×42 по центру (`MAIN_RUN_BOTTOM_PAD`). Стили кнопок — через
    `ui/widgets/stateful_button.py` (`StatefulButton.apply` с кэшем); `display_name` сокращает имя
    стратегии; `INFO_TITLE`/`INFO_TEXT` — тексты подсказки.
  - `ui/search_tab.py` — `SearchTab`: переключатели Discord/YouTube/Google/Cloudflare (сохранение в
    `check_services`), кнопка «Проверить стратегии»/«Остановить проверку» 286×34, `check_result` /
    `progress_label` (ход проверки), кнопка «Применить: <имя стратегии>» 286×34 — выбирает стратегию
    на вкладке `strategies`, сохраняет `last_bat`, не запускает.
  - `ui/logs_tab.py` — `LogsTab`: read-only `CTkTextbox` (Consolas 11) с логами winws2 и проверки,
    лимит `LOG_MAX_LINES = 5000` строк.
  - `ui/widgets/stateful_button.py` — `StatefulButton` (кэш последнего стиля кнопки, `apply`,
    `invalidate`), убирает дублирование configure-блоков.
  - `ui/widgets/info_tooltip.py` — `InfoTooltip(root, sidebar, title, text)`: кнопка `¡` внизу
    сайдбара и всплывающее окно подсказки (`show`/`hide`, отложенное скрытие по `<Leave>`).
  - `ui/widgets/icon.py` — `load_icon_image`, `render_app_icon`, `make_status_icon`,
    `make_info_symbol_image`.
  - `ui/widgets/strategy_dropdown.py` — `NestedDropdown` (два `tk.Toplevel` без рамки, меню 260 px /
    подменю 300 px, скролл при переполнении, закрытие по выбору/повторному клику/`<Configure>`/
    отложенному `FocusOut`/уходу курсора за пределы области 0.35 с).
  - `ui/widgets/tray_icon.py` — `TrayIcon` (pystray): левый клик — открыть окно, правый — кастомное
    меню, `set_running` меняет статусную иконку; колбэки в UI через `root.after`.
  - `ui/widgets/tray_menu.py` — `TrayMenu`: тёмное меню трея (DWM-углы, статусная иконка + заголовок,
    «Открыть окно», «Запустить»/«Остановить», «Закрыть»).
- `tests/` — pytest-тесты (см. раздел «Запуск»); `pytest.ini` — конфиг pytest;
  `requirements-dev.txt` — `-r requirements.txt` + `pytest==9.2.0`.
- `.gitignore` (`.venv/`, `__pycache__/`, `build/`, `dist/`, `*.spec`, `.pytest_cache/`,
  IDE/OS-мусор).

## Рантайм (в папке проекта его нет)

- `%APPDATA%\ZapretGUI\zapret\` — установленный Zapret: 24 `general*.bat`, `service.bat`,
  `bin\` (`winws2.exe` с `requireAdministrator`, WinDivert, `*.bin`), `lists\`, `lua\`, `utils\`.
  Пользовательские списки — `lists\*-user.txt`.
- `%APPDATA%\ZapretGUI\data\settings.json` — `last_bat`, `check_services`, `run_toggles`
  (`zapret`/`tgws`); `data\zapretgui.log` — лог приложения.
- `%APPDATA%\ZapretGUI\tgws\` — `TgWsProxy_windows.exe`, `version.txt`, `TgWsProxy_data\`
  (`config.json`, `proxy.log`, маркеры); при запуске из GUI — портативный режим.
- `%APPDATA%\ZapretGUI\ZapretGUI.exe` — рабочий exe; ярлык в меню «Пуск» — `Zapret GUI.lnk`
  (на рабочем столе exe удалён). Defender: точечное исключение на путь exe и процесс
  `ZapretGUI.exe` (эвристика `!ml` ругалась на onefile + цепочку cmd/bat при проверке стратегий).
- `general*.bat` вызывает `service.bat` и запускает `winws2.exe` через `start ... /min`; в нашей
  временной копии это заменено на `hidden_launcher`. На этом ПК `ConsentPromptBehaviorAdmin=0` —
  повышение прав без окна UAC.
- Версии: локальная из `service.bat` (`LOCAL_VERSION=2.0.0`) = latest на GitHub; TgWsProxy — из
  GitHub `Flowseal/tg-ws-proxy`.

## Важные проблемы / осторожно при правках

1. `winws2.exe` требует администратора: `TerminateProcess` из обычного процесса может дать отказ,
   поэтому `ZapretRunner.stop()` использует elevated `taskkill` через `ShellExecuteExW("runas")` и
   проверяет список процессов (иначе `RuntimeError`).
2. Обновление Zapret при запущенной стратегии: на этапе `copy` (`ZapretUpdateComponent`)
   стратегия останавливается, после обновления (в т.ч. при ошибке) перезапускается через токен;
   если остановить не удалось — обновление прерывается. TgWsProxy обновляется аналогично
   (`TgwsUpdateComponent`).
3. `NestedDropdown` чувствителен к фокусу — после правок проверять открытие/закрытие/выбор/скролл.
4. Tk-виджеты обновлять только из главного потока; фоновые колбэки идут через `dispatch`
   (`root.after(0, ...)`); ошибки в фоне пишутся в лог приложения.
5. Стиль: интерфейс и комментарии на русском; меню тёмное кастомное, `tk.Menu` не использовать;
   цвета/шрифты — только из `ui/theme.py`.
6. Тесты — в `tests/` (pytest); временные скрипты в `%TEMP%\opencode\test_*.py` — черновики.
   UI-тест `test_main_window.py` подменяет `threading.Thread` на синхронный и `messagebox`/
   `webbrowser`/`Updater`/`ZapretRunner`, не трогая реальные `%APPDATA%`/winws2/Telegram.

## Сборка exe (PyInstaller)

- В venv `pyinstaller 6.22.3`. Команда (из `C:\Users\user\Desktop\Zapret`):
  `.venv\Scripts\python.exe -m PyInstaller --noconfirm --clean --onefile --windowed --name ZapretGUI --icon assets\icon.ico --add-data "<abs>\assets;assets" --collect-all customtkinter --collect-all pystray --hidden-import pystray._win32 --distpath <куда> --workpath <temp> --specpath <temp> app.py`
  (`--add-data` — абсолютный путь; результат — `ZapretGUI.exe`). Готовый exe копируется в
  `%APPDATA%\ZapretGUI\ZapretGUI.exe`.
- В одном файле упакованы `assets/`, `core/`, `ui/`, customtkinter, pystray, Pillow, requests.
- Из-за ложного срабатывания Defender (`Trojan:Win32/Bearfoos.B!ml`) рассматривался переход на
  `--onedir`, но пока оставлен `--onefile` + точечное исключение Defender.
