# Zapret GUI — краткая шпаргалка для агента

GUI-оболочка (Python 3.13 + CustomTkinter) для Zapret `Flowseal/zapret-discord-youtube`
(обход DPI: `winws2.exe` + WinDivert). Код: `C:\Users\user\Desktop\Zapret`
(git, remote `https://github.com/xype4/ZapretUI`, ветка `main`).
**Ничего не коммитить и не пушить без явной просьбы пользователя.**
Полные заметки: `C:\Users\user\Documents\Проект по умолчанию\ZAPRET_NOTES.md`.
История разработки (чат с ИИ): `C:\Users\user\Desktop\ChactCopy.txt`.

## Запуск

- cwd: `C:\Users\user\Desktop\Zapret`; команда: `.venv\Scripts\python.exe app.py`.
- Зависимости venv: `customtkinter 6.0.0`, `requests 2.34.2` (+certifi, charset_normalizer,
  idna, urllib3, darkdetect, packaging). `requirements.txt`, README, тестов нет.
  Pillow в venv установлен, но кодом приложения не используется.

## Структура

- `app.py` — точка входа: `main()` настраивает CTk (dark/blue), окно 600×400 «Zapret GUI»,
  создаёт `MainWindow(app, get_zapret_dir())`.
- `core/` — внутренняя логика (без Tkinter):
  - `core/config.py` — пути в `%APPDATA%\ZapretGUI` (`zapret\`, `data\settings.json`),
    `get_zapret_dir`, `get_last_choice`, `set_last_choice`, `load/save_settings`.
  - `core/strategies.py` — `StrategyRepository(zapret_dir)`: `find_bats()` (только `general*.bat`),
    `group_bats(bats)` (General / General Fake / General Simple), `categorize`, `path`, `exists`.
  - `core/runner.py` — `ZapretRunner(zapret_dir, strategies)`: `launch(name)` — делает временную
    копию bat (`_zapret_hidden_*.bat`), заменяя `start "..." /min "%BIN%winws2.exe"` на вызов
    `core/launch_hidden.py`, и запускает её через `cmd.exe /c` с `CREATE_NO_WINDOW` (копия
    удаляется после завершения cmd); `core/launch_hidden.py` поднимает `winws2.exe` скрыто через
    `ShellExecuteW("runas", ..., SW_HIDE)` — консоль не появляется, bat при этом полностью
    отрабатывает (service.bat и т.д.); `stop()` — завершение `winws2.exe` (`TerminateProcess`,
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
- `ui/` — слой интерфейса:
  - `ui/main_window.py` — `MainWindow`: только вёрстка/виджеты и вызовы `core`. Элементы сверху
    вниз: заголовок «Выберите стратегию:», строка выбора (`NestedDropdown`; кнопка «Выбрать
    стратегию ▾» → после выбора `«<имя> ▾»`; справа от неё квадратная кнопка-иконка папки Zapret
    без текста, глиф `\uED25` Segoe MDL2 Assets), крупная зелёная кнопка по центру «Запустить»
    (ширина 286 = ширине строки выбора; при запущенном `winws2.exe` становится красной «Остановить»;
    без выбранной стратегии неактивна и серая `#555555`), красная кнопка «Обновить: <текущая> → <новая>»
    шириной 286 (появляется над кнопкой запуска только при наличии обновления; во время обновления
    на ней показываются «Загрузка... N%» / «Распаковка... N%» / «Установка...», затем скрывается).
    В правом верхнем углу окна — кнопка-иконка лупы (глиф `\uE721` Segoe MDL2 Assets): при наведении
    показывает тёмное информационное окно с пояснением, чем различаются General / General Fake /
    General Simple (`INFO_TITLE`, `INFO_TEXT`). Отдельных текстовых меток/статусов в окне нет — только верхний
    заголовок «Выберите стратегию:» и надписи на кнопках; ошибки/предупреждения показываются через
    `messagebox`. При закрытии окна (`WM_DELETE_WINDOW`) вызывается `runner.stop()` —
    автоостановка Zapret. Опрос `runner.status()` раз в секунду в главном потоке;
    проверка/скачивание обновлений — в daemon-потоке, UI обновляется через `root.after(0, ...)`.
  - `ui/dropdown.py` — `NestedDropdown`: два `tk.Toplevel` без рамки (`overrideredirect`,
    `-topmost`, фон `#1e1e1e`, hover `#2d5a88`, Segoe UI 12/11), меню 260 px / подменю 300 px;
    `CTkScrollableFrame` только если не влезает; закрытие по выбору, повторному клику,
    `<Configure>` главного окна и отложенной проверке `FocusOut` (150 мс + проверка фокуса в
    обоих окнах и курсора над ними — клик по пункту подменю не должен уничтожать меню раньше
    отпускания кнопки мыши).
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

## Чего пока нет (обсуждалось в чате, не реализовано)

- UAC-повышение самого GUI, лог вывода, кнопки установки службы/диагностики.
- Сборка PyInstaller (`--windowed --onefile`); архитектура под неё уже такая: всё в
  `%APPDATA%\ZapretGUI\` (`zapret\` + `data\`).
- `requirements.txt`, README.
