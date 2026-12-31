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
  packaging). `requirements.txt`, README, тестов нет.

## Структура

- `app.py` — точка входа: `main()` проверяет одноэкземплярность (`core/single_instance.py`:
  первый экземпляр слушает `127.0.0.1:47821`, повторный запуск шлёт ему `show`, показывает окно
  первого экземпляра и сразу выходит), настраивает CTk (dark/blue), окно 600×400 «Zapret GUI»,
  ставит иконку окна/панели задач (`assets/icon.ico`, `iconbitmap`) и AppUserModelID
  `ZapretGUI`, создаёт `MainWindow(app, get_zapret_dir())` и запускает иконку в трее
  `window.start_tray()`. При запуске с аргументом `--launch-hidden <exe> <args...>` работает как
  скрытый лаунчер `core/launch_hidden.py` (используется frozen-exe при запуске `winws2.exe`;
  проверка одноэкземплярности в этом режиме не выполняется).
- `assets/icon.png`, `assets/icon.ico` — тестовая иконка приложения (синий скруглённый квадрат
  с белой «Z» и зелёной точкой); используется в заголовке окна/панели задач, в трее и в шапке
  меню трея (в самом окне рядом с заголовком иконки нет).
- `ui/icon.py` — `load_icon_image(size)` (PIL-загрузка `assets/icon.png` с fallback-генерацией).
- `core/` — внутренняя логика (без Tkinter):
  - `core/config.py` — пути в `%APPDATA%\ZapretGUI` (`zapret\`, `data\settings.json`),
    `get_zapret_dir`, `get_last_choice`, `set_last_choice`, `load/save_settings`;
    `get_check_services()` / `set_check_services(dict)` — сохранение состояний переключателей
    сервисов в `settings.json` (ключ `check_services`: `{"Discord": bool, "YouTube": bool,
    "Google": bool, "Cloudflare": bool}`).
  - `core/strategies.py` — `StrategyRepository(zapret_dir)`: `find_bats()` (только `general*.bat`),
    `group_bats(bats)` (General / General Fake / General Simple), `categorize`, `path`, `exists`.
  - `core/single_instance.py` — `SingleInstance`: локальный сокет `127.0.0.1:47821`; `acquire()`
    возвращает False, если приложение уже запущено (и шлёт `show` первому экземпляру); `start()`
    слушает сокет, `close()` освобождает порт.
  - `core/runner.py` — `ZapretRunner(zapret_dir, strategies, debug_log_path=None)`: `launch(name)` — делает временную
    копию bat (`_zapret_hidden_*.bat`), заменяя `start "..." /min "%BIN%winws2.exe"` на вызов
    `core/launch_hidden.py` (в frozen-exe — `"<exe>" --launch-hidden ...`), и запускает её через `cmd.exe /c` с `CREATE_NO_WINDOW` (копия
    удаляется после завершения cmd); `core/launch_hidden.py` поднимает `winws2.exe` скрыто через
    `ShellExecuteW("runas", ..., SW_HIDE)` — консоль не появляется, bat при этом полностью
    отрабатывает (service.bat и т.д.); если задан `debug_log_path`, файл усекается, счётчик
    `debug_log_serial` увеличивается, в окружение передаётся `ZAPRET_DEBUG_LOG`, а `launch_hidden.py`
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
- `ui/tabs.py` — `TabManager`: единый менеджер вкладок (тёмная вертикальная панель значков
  слева шириной 64 px: активная вкладка с фоном `#2b2b2b` и фиолетовым индикатором `#8b7cf6`,
  иконки Segoe MDL2 Assets; справа контейнер страниц). Вкладки: `strategies` (иконка щита `\uEA18`,
  текущее содержимое), `empty` (иконка лупы `\uE721`: переключатели сервисов
  Discord / YouTube / Google / Cloudflare — состояния читаются из `settings.json`
  (`check_services`) и сохраняются при каждом переключении; кнопка «Проверить стратегии» /
  «Остановить проверку»; под ней `check_result` для сообщений «не найдена»/«прервана»/«ошибка»
  или зелёная кнопка `apply_strategy_btn` «Стратегия найдена: <имя>» — по нажатию выбирает
  стратегию на первой вкладке (`_select`, `set_last_choice`), переключает на `strategies`,
  но не запускает её) и `logs` (иконка списка `\uE8FD`: read-only `CTkTextbox` на всю
  страницу — живой текст логов winws2 и проверки стратегий, никуда не сохраняется);
  переключение — клик по иконке (`tabs.select(key)`), при смене вкладки закрываются меню/подсказка.
- `core/strategy_check.py` — `StrategyChecker(zapret_dir, runner=None, strategies=None, max_workers=24)`:
  своя проверка стратегий (не через `service.bat`): для каждого `general*.bat` запускает его через
  `ZapretRunner` (с `NO_UPDATE_CHECK=1`), ждёт появления `winws2.exe`, параллельно
  (`ThreadPoolExecutor`) проверяет цели из `utils\targets.txt` (или `DEFAULT_TARGETS`): для URL —
  `curl` HTTP1.1 / TLS1.2 / TLS1.3 (`OK` / `ERROR` / `SSL` / `UNSUP`), плюс `ping`; для `PING:ip` —
  только `ping`; затем останавливает стратегию. Лог никуда не пишется: `run(..., on_log=callback)`
  построчно отдаёт текст в callback и копит в `log_text` (в UI — на вкладке `logs`), обновляя его
  после каждой стратегии (в конце — итоги по OK/ошибкам/среднему пингу и лучшая стратегия);
  `cancel_event` прерывает проверку после текущей стратегии. В `run(services=[...])` проверяются
  только цели выбранных сервисов (группировка по имени цели: Discord / YouTube / Google /
  Cloudflare), стратегия считается подходящей, если все цели выбранных сервисов прошли (URL:
  все токены `OK`/`UNSUP`, ping-only: пинг не `Timeout`); при первой подходящей проверка
  останавливается, имя пишется в `found_strategy` и лог (`Найдена подходящая стратегия: ...`).
  На второй вкладке кнопка «Проверить стратегии» во время работы становится красной
  «Остановить проверку» (повторное нажатие выставляет `cancel_event`), после завершения
  возвращается обратно.
- `ui/` — слой интерфейса:
  - `ui/main_window.py` — `MainWindow`: только вёрстка/виджеты и вызовы `core`. Элементы сверху
    вниз: заголовок «Выберите стратегию:», строка выбора (`NestedDropdown`; кнопка «Выбрать
    стратегию ▾» → после выбора `«<имя> ▾»`; справа от неё квадратная кнопка-иконка папки Zapret
    без текста, глиф `\uED25` Segoe MDL2 Assets), крупная зелёная кнопка по центру «Запустить»
    (ширина 286 = ширине строки выбора; при запущенном `winws2.exe` становится красной «Остановить»;
    без выбранной стратегии неактивна и серая `#555555`), красная кнопка «Обновить: <текущая> → <новая>»
    шириной 286 (появляется над кнопкой запуска только при наличии обновления; во время обновления
    на ней показываются «Загрузка... N%» / «Распаковка... N%» / «Установка...», затем скрывается).
    Внизу левой панели вкладок — кнопка-иконка информации 44×38 (как кнопки вкладок; перевёрнутый «!»,
    `¡` рисуется через Pillow `make_info_symbol_image(20, 30)` и центрируется в CTkImage): при наведении
    показывает тёмное информационное окно справа от панели с пояснением, чем различаются
    General / General Fake / General Simple (`INFO_TITLE`, `INFO_TEXT`). Отдельных текстовых
    меток/статусов в окне нет — только верхний
    заголовок «Выберите стратегию:» и надписи на кнопках; ошибки/предупреждения показываются через
    `messagebox`. Закрытие окна (`WM_DELETE_WINDOW`) не завершает приложение и не останавливает
    стратегию — окно скрывается в трей (`_hide_to_tray`); окно возвращается через «Открыть окно»
    в меню трея. Финальное закрытие — только пункт «Закрыть» в трее (`_final_close`): принудительно
    останавливает `winws2.exe` (`runner.stop()`), останавливает трей и закрывает приложение.
    Опрос `runner.status()` раз в секунду в главном потоке; проверка/скачивание обновлений — в
    daemon-потоке, UI обновляется через `root.after(0, ...)`. Лог winws2 пишется во временный
    `%TEMP%\zapret_gui_winws_<pid>.log` (через `--debug=@<файл>`), UI опрашивает его каждые 200 мс
    (`_poll_winws_log`, смещение сбрасывается при смене `debug_log_serial`) и дописывает текст в
    `log_box` вкладки `logs`; туда же `_on_strategy_log` добавляет текст проверки стратегий;
    в `log_box` хранятся только последние 5000 строк (`MAX_LOG_LINES`) — старые удаляются из начала.
    Временный файл удаляется при финальном закрытии; в `%APPDATA%` логи не сохраняются.
  - `ui/tray.py` — `TrayIcon` (pystray + Pillow): иконка «ZapretGUI» в системном трее (в скрытых
    значках); `_TrayIcon` переопределяет `_on_notify`: левый клик — открыть окно, правый — показать
    кастомное меню. Колбэки из потока pystray пробрасываются в Tk через `_in_ui` (`root.after`).
  - `ui/tray_menu.py` — `TrayMenu`: тёмное всплывающее меню трея (как в макете): скруглённые углы
    (DWM), иконка + заголовок состояния («Выбрано: <имя>» / «Запущено: <имя>» / «Не выбрано»),
    разделитель и пункты «Открыть окно», «Запустить»/«Остановить» (текст зависит от состояния),
    «Закрыть»; закрывается по выбору, Escape, клику вне меню.
  - `ui/dropdown.py` — `NestedDropdown`: два `tk.Toplevel` без рамки (`overrideredirect`,
    `-topmost`, фон `#1e1e1e`, hover `#2d5a88`, Segoe UI 12/11), меню 260 px / подменю 300 px;
    `CTkScrollableFrame` только если не влезает; закрытие по выбору, повторному клику,
    `<Configure>` главного окна, отложенной проверке `FocusOut` (150 мс + проверка фокуса в
    обоих окнах и курсора над ними — клик по пункту подменю не должен уничтожать меню раньше
    отпускания кнопки мыши) и по уходу курсора за пределы меню/подменю/кнопки (опрос
    `winfo_pointerxy` каждые 100 мс; если курсор вне области дольше 0.35 с — `close()`).
- `lua/` — копия lua-скриптов Zapret, кодом приложения НЕ используется.
- `AGENTS.md`, `.gitignore` (игнорит `.venv/`, `__pycache__/`, IDE/OS-мусор).

## Рантайм (в папке проекта его нет)

- `%APPDATA%\ZapretGUI\zapret\` — установленный Zapret: 24 `general*.bat`, `service.bat`,
  `bin\` (winws2.exe с `requireAdministrator`, WinDivert, *.bin), `lists\`, `lua\`, `utils\`.
  Пользовательские списки — `lists\*-user.txt`.
- `%APPDATA%\ZapretGUI\data\settings.json` — `last_bat` (последняя выбранная стратегия).
- `general*.bat` сам вызывает `service.bat` (status/update/game/youtube/user lists) и делает
  `start "zapret: ..." /min bin\winws2.exe ...`; `cmd` после этого завершается, остаётся
  `winws2.exe`. На этом ПК `ConsentPromptBehaviorAdmin=0` — повышение прав происходит без
  окна UAC.
- Версии: локальная из `service.bat` (`LOCAL_VERSION=2.0.0`) = latest на GitHub.

## Важные проблемы / осторожно при правках

1. `winws2.exe` запускается с правами администратора: из обычного процесса
   `taskkill`/`TerminateProcess` дают «Отказано в доступе»; поэтому в `ZapretRunner.stop()`
   используется `ShellExecuteW("runas")` + `taskkill`.
2. Обновление при запущенном `winws2.exe` может упасть (занятые файлы в `bin\`); остановки
   перед обновлением в коде нет.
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
