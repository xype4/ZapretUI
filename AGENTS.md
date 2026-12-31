# Zapret GUI — краткая шпаргалка для агента

GUI-оболочка (Python 3.13 + CustomTkinter) для Zapret `Flowseal/zapret-discord-youtube`
(обход DPI: `winws2.exe` + WinDivert). Код: `C:\Users\user\Desktop\Zapret`.
Полные заметки: `C:\Users\user\Documents\Проект по умолчанию\ZAPRET_NOTES.md`.
История разработки (чат с ИИ): `C:\Users\user\Desktop\ChactCopy.txt`.

## Запуск

- cwd: `C:\Users\user\Desktop\Zapret`; команда: `.venv\Scripts\python.exe app.py`.
- Зависимости venv: `customtkinter 6.0.0`, `requests 2.34.2` (+certifi, charset_normalizer, idna, urllib3, darkdetect, packaging). `requirements.txt`, README, git, тестов нет.

## Файлы (весь код ~450 строк)

- `app.py` (16 строк) — окно 600×400 «Zapret GUI», тёмная тема/blue, `MainWindow(app, get_zapret_dir())`.
- `config.py` — все пути в `%APPDATA%\ZapretGUI`: `zapret\` (сам Zapret) и `data\` (`settings.json`, ключ `last_bat`). Функции: `get_zapret_dir`, `get_data_dir`, `load/save_settings`, `get/set_last_choice`.
- `ui.py` — `MainWindow(root, zapret_dir)`:
  - `_find_bats()` — только файлы `general*.bat` (lower startswith/endswith);
  - `categorize()` — `simple fake` → General Simple (3), `fake` → General Fake (5), иначе General (16);
  - виджеты: метка, кнопка «Выбрать стратегию ▾» → `NestedDropdown`, метка выбранного, «Запустить», «Открыть папку Zapret» (`_open_zapret_folder`: `os.startfile(zapret_dir)`), «Обновить» (создаётся, но пакуется только при наличии обновления), метка статуса;
  - `_select(name)`; `_run_selected()` — `subprocess.Popen(["cmd.exe","/c",path], cwd=zapret_dir, creationflags=CREATE_NO_WINDOW)`, затем `set_last_choice(name)`;
  - `_check_update()` — поток: проверка → «Загрузка... N%» → пересканирование bats + `dropdown.groups = grouped`; `_auto_check_update()` — при старте, только показывает/прячет кнопку;
  - `_show/_hide_update_btn` и `_set_status(text, color)` — через `root.after(0, ...)`; красный `#e74c3c`, зелёный `#2ecc71`.
- `dropdown.py` — `NestedDropdown(master, button_widget, groups, on_select)`: два `CTkToplevel` без рамки (`overrideredirect`, `-topmost`, фон `#1e1e1e`, hover `#2d5a88`, Segoe UI); меню 260 px (высота `min(категорий*34+12, 400)`), подменю 300 px (`min(элементов*30+12, 420)`) справа от меню; подменю открывается по `<Enter>`/`<Button-1>`; `_make_scrollable` — обычный `CTkFrame`, если влезает, иначе `CTkScrollableFrame`; закрытие: выбор, повторный клик, `<Configure>` master, `FocusOut` если `master.focus_get() is None`.
- `updater.py` — `get_latest_version()` (raw `.../main/.service/version.txt`), `get_local_version()` (`.service/version.txt` → рекурсивно `version.txt` → `LOCAL_VERSION` из `service.bat`), `is_update_available()` (строковое `!=`), `download_and_extract()` (GitHub API `releases/latest` → первый asset `*.zip` → временный файл → распаковка → единственная корневая папка архива → копирование поверх `zapret_dir`, каталоги через `rmtree`+`copytree`).
- `lua/` — копия lua-скриптов Zapret, кодом приложения НЕ используется. `__pycache__/` — игнор.

## Рантайм (в папке проекта его нет)

- `%APPDATA%\ZapretGUI\zapret\` — установленный Zapret: 24 `general*.bat`, `service.bat`, `bin\` (winws2.exe, WinDivert, *.bin), `lists\`, `lua\`, `utils\`. Пользовательские списки — `lists\*-user.txt`.
- `%APPDATA%\ZapretGUI\data\settings.json` — сейчас `{"last_bat": "general (ALT13).bat"}`.
- Версии: локальная из `service.bat` (`LOCAL_VERSION=2.0.0`) = latest на GitHub (2.0.0), обновление не требуется.
- `general*.bat` сам вызывает `service.bat` (status/update/game/youtube/user lists) и делает `start /min bin\winws2.exe ...`; UAC ни приложение, ни `general*.bat` не запрашивают.
- Релизный zip 2.0.0: одна корневая папка `zapret-discord-youtube-2.0.0/`, внутри `general*.bat`, `service.bat`, `lists/`, `lua/`, `utils/`, `bin/`. Файлов `version.txt` и `*-user.txt` в архиве нет.

## Важные проблемы / осторожно при правках

1. `preserve` в `updater.py` не работает: проверяется только корень `src_root`, а `lists\` перезаписывается целиком (`rmtree`+`copytree`) → `lists\*-user.txt` теряются. Чинить сохранением файлов внутри `lists\`.
2. Обновление при запущенном `winws2.exe` упадёт (занятые файлы в `bin\`); остановки/перезапуска процесса в коде нет.
3. Нет `try/finally` в `download_and_extract` (мусор в temp при ошибке); `_run_selected` не сбрасывает цвет статуса; сравнение версий строковое.
4. Фокус в `NestedDropdown` хрупкий (`focus_force` + `FocusOut`) — после любых правок меню проверять открытие/закрытие/скролл.
5. Tk-виджеты обновлять только из главного потока; рабочие потоки уже используют `root.after(0, ...)`.
6. Стиль: интерфейс и комментарии на русском; меню тёмное кастомное («как в Unreal»), `tk.Menu` не использовать.

## Чего пока нет (обсуждалось в чате, не реализовано)

- UAC-повышение (`IsUserAnAdmin` + `runas`), кнопка «Остановить», лог вывода, кнопки установки службы/диагностики.
- Сборка PyInstaller (`--windowed --onefile`); архитектура под неё уже такая: всё в `%APPDATA%\ZapretGUI\` (`zapret\` + `data\`).
- `requirements.txt`, README, git.

## Предпочтения пользователя (из чата)

- GUI вместо консоли, красивый тёмный интерфейс; вложенное меню категория → стратегия; кнопка «Обновить» только когда апдейт реально есть; статусы: красный «Требуется обновление: текущая X, новая Y», зелёный «Обновление не требуется» / «Обновлено до X»; скроллбар только при необходимости; при перемещении окна меню закрывается, а не зависает.
