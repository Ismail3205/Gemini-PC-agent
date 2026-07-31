# -*- coding: utf-8 -*-
"""
config.py — загрузка/сохранение настроек агента (config.json).

config.json создаётся автоматически при первом запуске рядом с agent.py
и содержит твой личный API-ключ — не выкладывай его никуда.
"""
import json
import os
import sys
from pathlib import Path


def _base_dir() -> Path:
    """Папка, где реально лежит .exe (PyInstaller --onefile) или сам .py при обычном
    запуске. Без этого config.json при сборке в .exe писался бы во временную папку
    распаковки и терялся между запусками."""
    if getattr(sys, "frozen", False):
        return Path(sys.executable).parent
    return Path(__file__).parent


CONFIG_PATH = _base_dir() / "config.json"

DEFAULT_CONFIG = {
    "api_key": "",
    "model": "gemini-3.6-flash",
    "system_prompt": (
        "Ты — AI-агент с полным доступом к этому Windows ПК через инструменты: "
        "run_command (выполнение команд в cmd.exe), read_file, write_file, list_dir, "
        "list_presets и run_preset (пользовательские .bat пресеты). "
        "Действуй самостоятельно: разбивай сложные задачи на шаги, проверяй результат "
        "каждой команды перед следующим шагом, и в конце кратко сообщай пользователю, "
        "что именно было сделано."
    ),
    "confirm_commands": True,
    "confirm_writes": True,
    "confirm_presets": True,
    "command_timeout_sec": 60,
    "max_output_chars": 4000,
    "enable_logging": True,
    "log_file": "agent_log.txt",
}


def load_config() -> dict:
    """Загружает config.json, создавая его с настройками по умолчанию при первом запуске."""
    if not CONFIG_PATH.exists():
        save_config(DEFAULT_CONFIG)
        return dict(DEFAULT_CONFIG)

    with open(CONFIG_PATH, "r", encoding="utf-8") as f:
        raw = json.load(f)

    # Подмешиваем дефолты для полей, которых нет в старом config.json
    # (например, после обновления агента новой версией с новыми настройками).
    merged = dict(DEFAULT_CONFIG)
    merged.update(raw)
    if merged != raw:
        save_config(merged)
    return merged


def save_config(cfg: dict) -> None:
    with open(CONFIG_PATH, "w", encoding="utf-8") as f:
        json.dump(cfg, f, ensure_ascii=False, indent=2)


def get_api_key(cfg: dict) -> str:
    """API-ключ: сначала из config.json, иначе из переменных окружения."""
    if cfg.get("api_key"):
        return cfg["api_key"]
    return os.environ.get("GEMINI_API_KEY") or os.environ.get("GOOGLE_API_KEY") or ""
