# -*- coding: utf-8 -*-
"""
tools.py — инструменты агента.

Функции без подчёркивания в начале имени (read_file, write_file, list_dir,
run_command, list_presets, run_preset) передаются в Gemini как tools=[...].
SDK строит схему для модели по их сигнатуре и docstring — сами функции при
этом НЕ вызываются напрямую (automatic_function_calling отключён в agent.py),
поэтому их тело намеренно пустое (raise). Реальное выполнение — только через
execute(), которая сначала спрашивает подтверждение для рискованных действий.
"""
import datetime
import subprocess
import sys
from pathlib import Path


def _base_dir() -> Path:
    """Папка, где реально лежит .exe (PyInstaller --onefile) или сам .py при обычном запуске."""
    if getattr(sys, "frozen", False):
        return Path(sys.executable).parent
    return Path(__file__).parent


PRESETS_DIR = _base_dir() / "presets"

_EXAMPLE_PRESETS = {
    "disk_usage.bat": (
        "@echo off\r\n"
        "REM description: Показать использование места на всех дисках\r\n"
        "wmic logicaldisk get caption,size,freespace\r\n"
    ),
    "show_tree.bat": (
        "@echo off\r\n"
        "REM description: Показать дерево папок и файлов. Аргумент - путь, "
        "например C:\\Users\\me\\Projects\r\n"
        "tree %1 /F\r\n"
    ),
}


def ensure_example_presets() -> None:
    """При первом запуске создаёт presets/ с парой примеров, если папки ещё нет.
    Важно для собранного .exe — там неоткуда взяться папке presets/ иначе."""
    if PRESETS_DIR.exists():
        return
    PRESETS_DIR.mkdir(parents=True, exist_ok=True)
    for filename, content in _EXAMPLE_PRESETS.items():
        (PRESETS_DIR / filename).write_text(content, encoding="utf-8")


# ---------- вспомогательные функции ----------

def _decode(data: bytes) -> str:
    """Пробуем несколько кодировок по очереди — вывод cmd.exe на русской Windows
    чаще всего в cp866, реже cp1251, иногда utf-8."""
    for enc in ("utf-8", "cp866", "cp1251"):
        try:
            return data.decode(enc)
        except UnicodeDecodeError:
            continue
    return data.decode("utf-8", errors="replace")


def _truncate(text: str, limit: int) -> str:
    if len(text) <= limit:
        return text
    cut = len(text) - limit
    return text[:limit] + f"\n...[обрезано, ещё {cut} симв.]"


def _log(cfg: dict, line: str) -> None:
    if not cfg.get("enable_logging", True):
        return
    ts = datetime.datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    log_path = _base_dir() / cfg.get("log_file", "agent_log.txt")
    try:
        with open(log_path, "a", encoding="utf-8") as f:
            f.write(f"[{ts}] {line}\n")
    except Exception:
        pass  # логирование не должно ронять агента


def _console_confirm_handler(description: str) -> bool:
    print(f"\n[?] Агент хочет: {description}")
    answer = input("    Выполнить? [y/N]: ").strip().lower()
    return answer in ("y", "yes", "д", "да")


# По умолчанию — консольный input() (для agent.py). gui_agent.py подставляет сюда
# своё модальное окно через set_confirm_handler(), чтобы не блокировать GUI-поток input()'ом.
CONFIRM_HANDLER = _console_confirm_handler


def set_confirm_handler(handler) -> None:
    global CONFIRM_HANDLER
    CONFIRM_HANDLER = handler


def _confirm(cfg: dict, category: str, description: str) -> bool:
    if not cfg.get(f"confirm_{category}", True):
        return True
    return CONFIRM_HANDLER(description)


# ---------- реальные реализации (вызываются только из execute) ----------

def _read_file_impl(path: str, cfg: dict) -> str:
    p = Path(path)
    if not p.exists():
        return f"ОШИБКА: файл не найден: {path}"
    if not p.is_file():
        return f"ОШИБКА: это не файл (возможно, папка): {path}"
    try:
        text = p.read_text(encoding="utf-8", errors="replace")
    except Exception as e:
        return f"ОШИБКА чтения: {e}"
    return _truncate(text, cfg.get("max_output_chars", 4000))


def _write_file_impl(path: str, content: str) -> str:
    try:
        p = Path(path)
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(content, encoding="utf-8")
        return f"OK: записано {len(content)} симв. в {path}"
    except Exception as e:
        return f"ОШИБКА записи: {e}"


def _list_dir_impl(path: str, cfg: dict) -> str:
    p = Path(path)
    if not p.exists():
        return f"ОШИБКА: папка не найдена: {path}"
    if not p.is_dir():
        return f"ОШИБКА: это не папка (возможно, файл): {path}"
    try:
        lines = []
        for item in sorted(p.iterdir()):
            if item.is_dir():
                lines.append(f"DIR  {item.name}")
            else:
                lines.append(f"FILE {item.name} ({item.stat().st_size} байт)")
        text = "\n".join(lines) if lines else "(папка пуста)"
        return _truncate(text, cfg.get("max_output_chars", 4000))
    except Exception as e:
        return f"ОШИБКА: {e}"


def _run_command_impl(command: str, cfg: dict) -> str:
    timeout = cfg.get("command_timeout_sec", 60)
    try:
        proc = subprocess.run(command, shell=True, capture_output=True, timeout=timeout)
    except subprocess.TimeoutExpired:
        return f"ОШИБКА: команда не завершилась за {timeout} сек (таймаут). Возможно, она интерактивная или зависла."
    except Exception as e:
        return f"ОШИБКА запуска: {e}"

    out = _decode(proc.stdout)
    err = _decode(proc.stderr)
    result = out
    if err:
        result += f"\n[stderr]\n{err}"
    result += f"\n[код возврата: {proc.returncode}]"
    return _truncate(result, cfg.get("max_output_chars", 4000))


def _preset_description(bat_path: Path) -> str:
    try:
        text = bat_path.read_text(encoding="utf-8", errors="replace")
    except Exception:
        return "(не удалось прочитать)"
    for line in text.splitlines():
        low = line.strip().lower()
        if low.startswith("rem description:") or low.startswith("rem описание:"):
            return line.strip().split(":", 1)[1].strip()
    return "(без описания — добавь 'REM description: ...' первой строкой в .bat)"


def _list_presets_impl() -> str:
    if not PRESETS_DIR.exists():
        return "Папка presets/ не найдена рядом со скриптом."
    bats = sorted(PRESETS_DIR.glob("*.bat"))
    if not bats:
        return "Пресетов пока нет. Положи .bat файлы в папку presets/ (см. README)."
    lines = [f"{b.stem} — {_preset_description(b)}" for b in bats]
    return "\n".join(lines)


def _run_preset_impl(name: str, args: str, cfg: dict) -> str:
    # Path(name).stem защищает от выхода за пределы presets/ через "../" или полный путь —
    # берётся только имя файла без папок и расширения.
    safe_stem = Path(name).stem
    bat_path = PRESETS_DIR / f"{safe_stem}.bat"
    if not bat_path.exists():
        return f"ОШИБКА: пресет '{name}' не найден в presets/. Вызови list_presets, чтобы посмотреть доступные."
    command = f'"{bat_path}" {args}'.strip()
    return _run_command_impl(command, cfg)


# ---------- функции-схемы для Gemini (тело не используется, см. execute) ----------

def read_file(path: str) -> str:
    """Читает и возвращает текстовое содержимое файла на этом Windows ПК.

    Args:
        path: Путь к файлу, абсолютный или относительный, например "C:\\Users\\me\\notes.txt".
    """
    raise NotImplementedError("вызывается только через execute()")


def write_file(path: str, content: str) -> str:
    """Создаёт новый или перезаписывает существующий текстовый файл на этом ПК.

    Args:
        path: Путь к файлу, абсолютный или относительный.
        content: Полный текст, который нужно записать в файл.
    """
    raise NotImplementedError("вызывается только через execute()")


def list_dir(path: str = ".") -> str:
    """Показывает список файлов и подпапок внутри указанной директории.

    Args:
        path: Путь к директории. По умолчанию — текущая рабочая папка агента.
    """
    raise NotImplementedError("вызывается только через execute()")


def run_command(command: str) -> str:
    """Выполняет команду в Windows cmd.exe этого ПК и возвращает её вывод.

    Args:
        command: Точная командная строка, например "dir", "ipconfig" или "python --version".
    """
    raise NotImplementedError("вызывается только через execute()")


def list_presets() -> str:
    """Показывает список доступных пользовательских .bat пресетов с их описаниями."""
    raise NotImplementedError("вызывается только через execute()")


def run_preset(name: str, args: str = "") -> str:
    """Запускает один из пользовательских .bat пресетов из папки presets/.

    Args:
        name: Имя пресета — имя .bat файла без расширения, см. list_presets.
        args: Необязательная строка аргументов, которая будет передана в .bat.
    """
    raise NotImplementedError("вызывается только через execute()")


# ---------- диспетчер: сюда идут реальные вызовы из agent.py ----------

def execute(name: str, args: dict, cfg: dict) -> str:
    """Выполняет инструмент по имени, спрашивая подтверждение где это включено в config."""
    if name == "read_file":
        return _read_file_impl(args.get("path", ""), cfg)

    if name == "list_dir":
        return _list_dir_impl(args.get("path", "."), cfg)

    if name == "list_presets":
        return _list_presets_impl()

    if name == "write_file":
        path = args.get("path", "")
        content = args.get("content", "")
        note = " [файл существует — будет перезаписан]" if Path(path).exists() else " [новый файл]"
        desc = f"записать файл '{path}'{note}, {len(content)} симв."
        if not _confirm(cfg, "writes", desc):
            return "ОТКЛОНЕНО пользователем."
        result = _write_file_impl(path, content)
        _log(cfg, f"write_file {path} -> {result}")
        return result

    if name == "run_command":
        command = args.get("command", "")
        desc = f"выполнить команду: {command}"
        if not _confirm(cfg, "commands", desc):
            return "ОТКЛОНЕНО пользователем."
        result = _run_command_impl(command, cfg)
        _log(cfg, f"run_command: {command}")
        return result

    if name == "run_preset":
        preset_name = args.get("name", "")
        preset_args = args.get("args", "")
        desc = f"запустить пресет '{preset_name}' {preset_args}".strip()
        if not _confirm(cfg, "presets", desc):
            return "ОТКЛОНЕНО пользователем."
        result = _run_preset_impl(preset_name, preset_args, cfg)
        _log(cfg, f"run_preset {preset_name} {preset_args}")
        return result

    return f"ОШИБКА: неизвестный инструмент '{name}'"
