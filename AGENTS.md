# Zapret GUI — краткая шпаргалка для агента

GUI-оболочка (Python 3.13 + CustomTkinter) для Zapret `Flowseal/zapret-discord-youtube`
(обход DPI: `winws2.exe` + WinDivert). Код: `C:\Users\user\Desktop\Zapret`
(git, remote `https://github.com/xype4/ZapretUI`, ветка `main`).
**Ничего не коммитить и не пушить без явной просьбы пользователя.**
Полные заметки: `C:\Users\user\Documents\Проект по умолчанию\ZAPRET_NOTES.md`.
История разработки (чат с ИИ): `C:\Users\user\Desktop\ChactCopy.txt`.

## Запуск

- cwd: `C:\Users\user\Desktop\Zapret`; команда: `.venv\Scripts\python.exe app.py`.
- Зависимости venv: `customtkinter 6.0.0`, `requests 2.34.2`, `pystray 0.19.5`,
  `Pillow 13.0.0`, `six 1.17.0` (+certifi, charset_normalizer, idna, urllib3, darkdetect,
  packaging); зафиксированы в `requirements.txt` (README, тестов нет).

## Структура

- `app.py` — точка входа: `main()` проверяет одноэкземплярность (`core/single_instance.py`:
  первый экземпляр слушает `127.0.0.1:47821`, повторный запуск шлёт ему `show`, показывает окно
  первого экземпляра и сразу выходит), настраивает CTk (dark/blue), окно 600×400 «Zapret GUI»,
  ставит иконку окна/панели задач (`assets/icon.ico`, `iconbitmap`) и AppUserModelID
  `ZapretGUI`, создаёт `MainWindow(app, get_zapret_dir())` и запускает иконку в трее
  `window.start_tray()`. При запуске с аргументом `--launch-hidden <exe> <args...>` работает как
  скрытый лаунчер `core/hidden_launcher.py` (используется frozen-exe при запуске `winws2.exe`;
  проверка одноэкземплярности в этом режиме не выполняется).
- `assets/icon.png`, `assets/icon.ico` — иконка приложения: синий скруглённый квадрат с белой
  «Z» (без точки состояния; градиент `COLOR_ICON_TOP`→`COLOR_ICON_BOTTOM`, сгенерирована
  `render_app_icon`); используется в заголовке окна/панели задач (в самом окне рядом с заголовком
  иконки нет). Иконки трея и меню трея — отдельные статусные варианты `make_status_icon(running)`:
  с красной точкой внизу справа, когда стратегия не запущена, и с зелёной, когда запущена
  (`TrayIcon.set_running`, `TrayMenu._header_icons`).
- `ui/widgets/icon.py` — `load_icon_image(size)` (PIL-загрузка `assets/icon.png` с fallback-генерацией).
- `core/` — внутренняя логика (без Tkinter):
  - `core/config.py` — пути в `%APPDATA%\ZapretGUI` (`zapret\`, `data\settings.json`),
    `get_zapret_dir`, `get_last_choice`, `set_last_choice`, `load/save_settings`;
    `get_check_services()` / `set_check_services(dict)` — сохранение состояний переключателей
    сервисов в `settings.json` (ключ `check_services`: `{"Discord": bool, "YouTube": bool,
    "Google": bool, "Cloudflare": bool}`); `get_run_toggles()` / `set_run_toggles(dict)` —
    переключатели «Запускать Zapret/TgWsProxy» (ключ `run_toggles`: `{"zapret": bool, "tgws": bool}`,
    по умолчанию оба True).
  - `core/strategies.py` — `StrategyRepository(zapret_dir)`: `find_bats()` (только `general*.bat`),
    `group_bats(bats)` (General / General Fake / General Simple), `categorize`, `path`, `exists`.
  - `core/single_instance.py` — `SingleInstance`: локальный сокет `127.0.0.1:47821`; `acquire()`
    возвращает False, если приложение уже запущено (и шлёт `show` первому экземпляру); `start()`
    слушает сокет, `close()` освобождает порт.
  - `core/runner.py` — `ZapretRunner(zapret_dir, strategies, debug_log_path=None)`: `launch(name)` — делает временную
    копию bat (`_zapret_hidden_*.bat`), заменяя `start "..." /min "%BIN%winws2.exe"` на вызов
    `core/hidden_launcher.py` (в frozen-exe — `"<exe>" --launch-hidden ...`), и запускает её через `cmd.exe /c` с `CREATE_NO_WINDOW` (копия
    удаляется после завершения cmd); `core/hidden_launcher.py` поднимает `winws2.exe` скрыто через
    `ShellExecuteW("runas", ..., SW_HIDE)` — консоль не появляется, bat при этом полностью
    отрабатывает (service.bat и т.д.); если задан `debug_log_path`, файл усекается, счётчик
    `debug_log_serial` увеличивается, в окружение передаётся `ZAPRET_DEBUG_LOG`, а `hidden_launcher.py`
    добавляет к аргументам `winws2.exe` штатный `--debug=@<файл>` (лог winws2); `stop()` — завершение `winws2.exe` (`TerminateProcess`,
    а при отказе доступа — `taskkill /F /T /IM winws2.exe` с повышением через
    `ShellExecuteExW("runas")` с ожиданием taskkill); результат проверяется по списку процессов,
    и если `winws2.exe` остался — бросается `RuntimeError` (UI показывает ошибку, а не ложное
    «остановлен»); `status()` → `(running, last_started)`,
    `is_running()`, `running_pids()` (снимок процессов Windows через `CreateToolhelp32Snapshot`).
  - `core/updater.py` — `Updater(zapret_dir)`: `check()` → `(available, latest, local)`
    (`get_latest_version` с raw GitHub, `get_local_version`: `.service\version.txt` → рекурсивно
    `version.txt` → `LOCAL_VERSION` из `service.bat`), `download_and_extract(progress_cb)` —
    релизный zip с GitHub API, распаковка, копирование поверх; `lists\*-user.txt` сохраняются,
    временные файлы чистятся в `finally`.
- `core/strategy_check.py` — `StrategyChecker(zapret_dir, runner=None, strategies=None, max_workers=24, check_timeout=15.0)`:
  своя проверка стратегий (не через `service.bat`): для каждого `general*.bat` запускает его через
  `ZapretRunner` (с `NO_UPDATE_CHECK=1`), ждёт появления `winws2.exe`, параллельно
  (`ThreadPoolExecutor`) проверяет цели из `utils\targets.txt` (или `DEFAULT_TARGETS`): для URL —
  `curl` HTTP1.1 / TLS1.2 / TLS1.3 (`OK` / `ERROR` / `SSL` / `UNSUP`), плюс `ping`; для `PING:ip` —
  только `ping`; затем останавливает стратегию. Лог никуда не пишется: `run(..., on_log=callback)`
  построчно отдаёт текст в callback и копит в `log_text` (в UI — на вкладке `logs`), обновляя его
  после каждой стратегии (в конце — итоги по OK/ошибкам/среднему пингу и лучшая стратегия);
  `run(..., on_progress=callback)` дополнительно сообщает ход проверки
  `(strategy, target, result, done, total)` — в UI это строка прогресса на вкладке поиска
  («Проверка: <стратегия>» + «<цель> — <результат> (done/total)»);
  жёсткий лимит на проверку одной стратегии — `check_timeout` (по умолчанию 15 с,
  `DEFAULT_CHECK_TIMEOUT`): незавершённые проверки помечаются `ERROR`/`Timeout`, в лог пишется
  «Превышено время проверки стратегии», пул `_NonBlockingPool` при выходе не ждёт зависших потоков;
  `cancel_event` прерывает проверку после текущей стратегии. В `run(services=[...])` проверяются
  только цели выбранных сервисов (группировка по имени цели: Discord / YouTube / Google /
  Cloudflare), стратегия считается подходящей, если все цели выбранных сервисов прошли (URL:
  все токены `OK`/`UNSUP`, ping-only: пинг не `Timeout`); при первой подходящей проверка
  останавливается, имя пишется в `found_strategy` и лог (`Найдена подходящая стратегия: ...`).
- `core/telegram_proxy.py` — `TgWsProxyManager(base_dir=None)` (каталог по умолчанию
  `%APPDATA%\ZapretGUI\tgws`): скачивание `TgWsProxy_windows.exe` (последний релиз
  `Flowseal/tg-ws-proxy` через `releases/latest/download`, `requests` с прогрессом, при сбое —
  запасной системный `curl.exe`, запись во временный `.part` и атомарная замена), `is_downloaded()`,
  `start()` — запуск `TgWsProxy_windows.exe --portable` с `CREATE_NO_WINDOW` (создаёт маркер
  `.first_run_done_mtproto`, чтобы не показывалось первое окно TgWsProxy), `stop()` —
  `taskkill /F /T /PID` (и добивание оставшихся процессов `TgWsProxy_windows.exe`),
  `is_running()`, `owns_process()`, `get_proxy_config()` → `(port, secret)` из
  `TgWsProxy_data\config.json`, `get_proxy_url()` → `tg://proxy?server=127.0.0.1&port=<port>&secret=dd<secret>`;
  версии: при загрузке сохраняется `version.txt` рядом с exe,
  `get_local_version()`/`get_latest_version()` (GitHub API `releases/latest`, fallback — редирект
  `/releases/latest`), `check_update()` → `(available, latest, local)` (если последняя версия не
  получена — available=False; без `version.txt` локальная версия считается неизвестной, и
  обновление доступно). TgWsProxy — локальный MTProto-прокси (127.0.0.1:1443),
  поднимающий туннель к Telegram через WebSocket (`kws*.web.telegram.org`) и доступный IP
  `149.154.167.220`; пользовательские данные TgWsProxy хранятся в его портативной папке
  `TgWsProxy_data`.
- `ui/` — слой интерфейса (4 файла интерфейса + тема):
  - `ui/theme.py` — **единое место для цветов, шрифтов, размеров и иконок**: палитра (`COLOR_*`),
    шрифты (`FONT_*`, путь к `segoeuib.ttf`), размеры окна/сайдбара/
    кнопок/меню, глифы вкладок (`ICON_TAB_*`), `WINDOW_*`, `APPEARANCE_MODE`, `COLOR_THEME`,
    `APP_USER_MODEL_ID`. В остальных `.py` нет захардкоженных цветов и шрифтов — только `theme.*`.
  - `ui/main_window.py` — `MainWindow`: рисует тулбар (`sidebar` — тёмная панель 64 px со
    значками вкладок `strategies`/`search`/`logs`: активная вкладка с фоном `#2b2b2b` и
    индикатором `#8b7cf6`; внизу тулбара кнопка-иконка папки `\uED25` (`_build_folder_button`,
    над кнопкой информации, открывает `%APPDATA%\ZapretGUI` через `_open_appdata_folder`) и
    кнопка информации) и контейнер (`content`); при клике по иконке в контейнер
    подставляется соответствующая страница (`_add_tab`/`select_tab`). Здесь же связка с `core`
    (StrategyRepository, ZapretRunner, StrategyChecker, Updater), обновление (перед этапом `copy`
    запущенная стратегия останавливается, после обновления — в том числе при ошибке — перезапускается
    через `_restart_after_update`; во время обновления кнопка запуска игнорируется), трей, single-instance,
    проверка/лог winws2, информационная подсказка внизу тулбара (кнопка 44×38, перевёрнутый «!»
    `¡` рисуется через Pillow `make_info_symbol_image`, при наведении тёмное окно с отличиями
    General / General Fake / General Simple). Закрытие окна (`WM_DELETE_WINDOW`) скрывает окно в
    трей (`_hide_to_tray`), не останавливая стратегию; финальное закрытие — пункт «Закрыть» в
    трее (`_final_close`): останавливает `winws2.exe` и запущенный им TgWsProxy (`owns_process()`),
    трей, удаляет временный лог, закрывает окно. Главная вкладка объединяет Zapret и TgWsProxy:
    `_update_tgws()` — фоновая загрузка/обновление TgWsProxy в `%APPDATA%\ZapretGUI\tgws`
    с прогрессом в статусе/кнопке (`_on_tgws_download_progress`/`_apply_tgws_download_progress`);
    если прокси был запущен — в воркере останавливается перед загрузкой и перезапускается после
    (в том числе при ошибке), затем `_begin_launching({"zapret": False, "tgws": True})`;
    `_auto_check_tgws_update()`/`_apply_tgws_update_info()` проверяют версию в фоне (если exe
    скачан), `_refresh_tgws_update_ui()` держит кнопку обновления TgWsProxy всегда видимой:
    красная активная «Обновить TgWsProxy» (не скачан или старая версия) или «Скачивание... N%»,
    либо зелёная неактивная «TgWsProxy актуален»; аналогично кнопка Zapret (`_show_update_btn` —
    красная «Обновить Zapret», `_hide_update_btn` — зелёная неактивная «Zapret актуален»).
    `_open_in_telegram()` открывает `get_proxy_url()` через `webbrowser.open`: если
    `Telegram.exe` уже запущен (`find_process_ids("Telegram.exe")`) — отправляет ссылку сразу;
    если нет — запускает Telegram, ждёт появления процесса и через ~1.5 с повторно отправляет
    `tg://`-ссылку (первый запуск Telegram может проигнорировать URL); при неудаче копирует
    ссылку в буфер и показывает её. Кнопка «Открыть в Telegram» активна только при запущенном
    TgWsProxy и доступном конфиге (`set_open_tg_enabled` в `_refresh_telegram_state`).
    `_zapret_installed()` = есть `bat_files`; `_refresh_switch_states()` →
    `apply_switch_availability`: если Zapret не установлен или TgWsProxy не скачан, соответствующий
    переключатель неактивен и выключен (сохранённые `run_toggles` при этом не теряются);
    `_on_run_toggles_change()` обновляет сохранённые значения только для доступных компонентов;
    `_toggle_run()` → `_start_all()` запускает Zapret (если выбран `selected_name` и включён
    переключатель `run_zapret`) и/или TgWsProxy (если скачан и включён `run_tgws`) и ждёт оба
    компонента в `_launch_tick` (анимация «Запуск.», `LAUNCH_TIMEOUT_MS`), либо `_stop_all()`
    останавливает всё запущенное в фоновом потоке («Остановка...»); `_refresh_running()` обновляет
    `_is_running`/`_tg_running`, кнопку и трей (зелёная точка, если работает хотя бы один
    компонент); `_refresh_telegram_state()` обновляет кнопку «Открыть в Telegram», доступность
    переключателей и кнопку обновления TgWsProxy; `_poll_running`
    раз в секунду. Трей-меню: при запущенном только TgWsProxy заголовок «Запущено: Telegram».
    Опрос `runner.status()` раз в секунду; обновления — в daemon-потоке, UI через `root.after(0, ...)`.
    Лог winws2 пишется во временный `%TEMP%\zapret_gui_winws_<pid>.log` (через `--debug=@<файл>`),
    `_poll_winws_log` каждые 200 мс дочитывает его (смещение сбрасывается при смене
    `debug_log_serial`) и добавляет в `LogsTab`; в `%APPDATA%` логи не сохраняются.
  - `ui/strategies_tab.py` — `StrategiesTab`: главная вкладка из двух колонок (разделены
    `COLOR_SEPARATOR`), без заголовков/статусных подписей: в строке 0 сверху всегда стоят кнопки
    обновления 218×36 — слева Zapret (красная активная «Обновить Zapret» или зелёная
    неактивная «Zapret актуален»), справа TgWsProxy (красная активная «Обновить TgWsProxy» /
    «Скачивание... N%» или зелёная неактивная «TgWsProxy актуален»); ниже в строке 1 слева кнопка
    выбора стратегии (`NestedDropdown`, 218 px; `set_strategy_enabled` делает её неактивной, если
    Zapret не установлен), справа напротив неё кнопка «Открыть в Telegram» (активна при запущенном
    TgWsProxy); в строке 2 — переключатели
    «Запускать Zapret» и «Запускать TgWsProxy» (`apply_switch_availability` отключает и сбрасывает
    недоступный переключатель). Внизу контейнера (`side="bottom"`) горизонтальный разделитель и
    единая кнопка «Запустить»/«Остановить» 286×42 по центру (зелёная/красная/серая неактивная;
    `MAIN_RUN_BOTTOM_PAD`) — прижата к низу; при запуске анимированные «Запуск.»/«Запуск..»/
    «Запуск...» (`LAUNCH_ANIMATION_MS = 350`), при остановке «Остановка...». Имя в кнопке выбора
    сокращается (`display_name`: без `general`/`.bat`/скобок, до 20 символов), полное имя остаётся
    в выпадающем меню. Тексты `INFO_TITLE`/`INFO_TEXT` для подсказки. Содержимое вкладок — с
    отступами `PAGE_PAD_X = 32`, `PAGE_PAD_Y = 28`.
  - `ui/search_tab.py` — `SearchTab`: содержимое вкладки поиска (переключатели Discord/YouTube/
    Google/Cloudflare с сохранением в `settings.json` → `check_services`; кнопка «Проверить
    стратегии»/«Остановить проверку» 286×34; под ней `check_result` для сообщений или зелёная
    кнопка «Применить: <имя стратегии>» 286×34 — по нажатию выбирает стратегию на первой вкладке, сохраняет
    `last_bat`, переключает на `strategies`, но не запускает); во время проверки вместо результата
    показывается `progress_label` — какая стратегия проверяется и какая цель/результат (`done/total`).
  - `ui/logs_tab.py` — `LogsTab`: read-only `CTkTextbox` (Consolas 11) на всю вкладку с логами
    winws2 и проверки стратегий; `append()` хранит только последние `LOG_MAX_LINES = 5000` строк.
  - `ui/widgets/icon.py` — `load_icon_image(size)` (PIL-загрузка `assets/icon.png`, fallback),
    `render_app_icon(size)` (рендер основной иконки без точки), `make_status_icon(running, size)`
    (иконка с красной/зелёной точкой для трея и меню трея), `make_info_symbol_image(...)`
    для перевёрнутого «!».
  - `ui/widgets/strategy_dropdown.py` — `NestedDropdown`: два `tk.Toplevel` без рамки
    (`overrideredirect`, `-topmost`, цвета/шрифты из `theme`), меню 260 px / подменю 300 px;
    `CTkScrollableFrame` только если не влезает; закрытие по выбору, повторному клику,
    `<Configure>` главного окна, отложенной проверке `FocusOut` (150 мс + проверка фокуса в
    обоих окнах и курсора над ними — клик по пункту подменю не должен уничтожать меню раньше
    отпускания кнопки мыши) и по уходу курсора за пределы меню/подменю/кнопки (опрос
    `winfo_pointerxy` каждые 100 мс; если курсор вне области дольше 0.35 с — `close()`).
  - `ui/widgets/tray_icon.py` — `TrayIcon` (pystray + Pillow): иконка «ZapretGUI» в системном трее;
    `_TrayIcon` переопределяет `_on_notify`: левый клик — открыть окно, правый — показать
    кастомное меню; `set_running(running)` меняет иконку с красной точкой на зелёную и обратно.
    Колбэки из потока pystray пробрасываются в Tk через `_in_ui` (`root.after`).
  - `ui/widgets/tray_menu.py` — `TrayMenu`: тёмное всплывающее меню трея (цвета/шрифты из `theme`):
    скруглённые углы (DWM), иконка состояния (красная/зелёная точка) + заголовок
    («Выбрано: <имя>» / «Запущено: <имя>» / «Не выбрано»), разделитель и пункты «Открыть окно»,
    «Запустить»/«Остановить», «Закрыть»; закрывается по выбору, Escape, клику вне меню.
- `AGENTS.md`, `.gitignore` (игнорит `.venv/`, `__pycache__/`, IDE/OS-мусор).

## Рантайм (в папке проекта его нет)

- `%APPDATA%\ZapretGUI\zapret\` — установленный Zapret: 24 `general*.bat`, `service.bat`,
  `bin\` (winws2.exe с `requireAdministrator`, WinDivert, *.bin), `lists\`, `lua\`, `utils\`.
  Пользовательские списки — `lists\*-user.txt`.
- `%APPDATA%\ZapretGUI\data\settings.json` — `last_bat` (последняя выбранная стратегия),
  `check_services`, `run_toggles` (`zapret`/`tgws`); у TgWsProxy свои данные в
  `%APPDATA%\ZapretGUI\tgws\TgWsProxy_data` (при запуске из нашего GUI, портативный режим).
- `general*.bat` сам вызывает `service.bat` (status/update/game/youtube/user lists) и делает
  `start "zapret: ..." /min bin\winws2.exe ...`; `cmd` после этого завершается, остаётся
  `winws2.exe`. На этом ПК `ConsentPromptBehaviorAdmin=0` — повышение прав происходит без
  окна UAC.
- Версии: локальная из `service.bat` (`LOCAL_VERSION=2.0.0`) = latest на GitHub.

## Важные проблемы / осторожно при правках

1. `winws2.exe` запускается с правами администратора: из обычного процесса
   `taskkill`/`TerminateProcess` дают «Отказано в доступе»; поэтому в `ZapretRunner.stop()`
   используется `ShellExecuteW("runas")` + `taskkill`.
2. Обновление при запущенном `winws2.exe`: перед копированием файлов (`stage_cb("copy")`)
   стратегия останавливается, после обновления перезапускается; если остановить не удалось —
   обновление прерывается с ошибкой (занятые файлы в `bin\`).
3. Фокус в `NestedDropdown` хрупкий — после любых правок меню проверять открытие/закрытие/
   выбор пункта/скролл (отложенная проверка `FocusOut` уже спасает выбор при клике).
4. Tk-виджеты обновлять только из главного потока; рабочие потоки используют `root.after(0, ...)`.
5. Стиль: интерфейс и комментарии на русском; меню тёмное кастомное («как в Unreal»),
   `tk.Menu` не использовать. Цвета/шрифты — стандартные тёмная тема CTk + blue; иконок нет.

## Сборка exe (PyInstaller)

- В venv установлен `pyinstaller 6.22.3`. Команда (из `C:\Users\user\Desktop\Zapret`):
  `.venv\Scripts\python.exe -m PyInstaller --noconfirm --clean --onefile --windowed --name ZapretGUI --icon assets\icon.ico --add-data "<abs>\assets;assets" --collect-all customtkinter --collect-all pystray --hidden-import pystray._win32 --distpath <куда> --workpath <temp> --specpath <temp> app.py`
  (`--add-data` нужен абсолютный путь; результат — `ZapretGUI.exe`).
- В одном файле упакованы `assets/`, `core/`, `ui/`, customtkinter, pystray, Pillow, requests.
