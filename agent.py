#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Gemini PC Agent — терминальный AI-агент с доступом к файлам и cmd.exe этого Windows ПК.

Каждое сообщение уходит в Gemini вместе со списком инструментов (function calling).
Модель решает, что вызвать; агент выполняет это локально и спрашивает подтверждение
для рискованных действий (см. config.json), затем результат уходит обратно в диалог.

Запуск:  python agent.py     (или двойной клик run.bat)
"""
import sys

try:
    # Без этого print() с кириллицей/спецсимволами может упасть в старом cmd.exe
    # на некоторых системах. errors="replace" гарантирует, что вывод не уронит агента.
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    sys.stderr.reconfigure(encoding="utf-8", errors="replace")
except Exception:
    pass

from google import genai
from google.genai import types

import config as cfgmod
import tools

MAX_STEPS_PER_TURN = 25  # защита от зацикливания вызовов инструментов подряд за один ход

TOOL_FUNCTIONS = [
    tools.read_file,
    tools.write_file,
    tools.list_dir,
    tools.run_command,
    tools.list_presets,
    tools.run_preset,
]


def first_run_setup(cfg: dict) -> dict:
    print("=== Первый запуск ===")
    print("Нужен API-ключ Gemini из Google AI Studio: https://aistudio.google.com/apikey")
    key = input("Вставь API-ключ: ").strip()
    cfg["api_key"] = key
    cfgmod.save_config(cfg)
    print(f"Ключ сохранён в {cfgmod.CONFIG_PATH.name}. Поменять его можно там же в любой момент.\n")
    return cfg


def run_function_calls(chat, response, cfg: dict):
    """Пока модель просит вызвать инструменты — выполняем их и отдаём результат обратно."""
    steps = 0
    while getattr(response, "function_calls", None):
        steps += 1
        if steps > MAX_STEPS_PER_TURN:
            print(f"[!] Больше {MAX_STEPS_PER_TURN} вызовов подряд за один ход — "
                  f"останавливаюсь, чтобы не зациклиться.")
            break

        response_parts = []
        for fc in response.function_calls:
            call_args = dict(fc.args) if fc.args else {}
            result = tools.execute(fc.name, call_args, cfg)
            preview = result if len(result) < 200 else result[:200] + "..."
            print(f"    > {fc.name}({call_args}) -> {preview}")
            response_parts.append(
                types.Part.from_function_response(name=fc.name, response={"result": result})
            )

        response = chat.send_message(response_parts)
    return response


def main():
    cfg = cfgmod.load_config()
    tools.ensure_example_presets()

    if not cfgmod.get_api_key(cfg):
        cfg = first_run_setup(cfg)

    client = genai.Client(api_key=cfgmod.get_api_key(cfg))

    chat_config = types.GenerateContentConfig(
        system_instruction=cfg["system_prompt"],
        tools=TOOL_FUNCTIONS,
        automatic_function_calling=types.AutomaticFunctionCallingConfig(disable=True),
    )

    try:
        chat = client.chats.create(model=cfg["model"], config=chat_config)
    except Exception as e:
        print(f"Не удалось запустить модель '{cfg['model']}': {e}")
        print("Проверь api_key и model в config.json (актуальные имена моделей см. в README).")
        sys.exit(1)

    print(f"=== Gemini PC Agent | модель: {cfg['model']} ===")
    print("Опиши задачу обычным текстом. 'exit' — выход, 'presets' — список .bat пресетов.\n")

    while True:
        try:
            user_input = input("Вы: ").strip()
        except (KeyboardInterrupt, EOFError):
            print("\nПока!")
            break

        if not user_input:
            continue
        low = user_input.lower()
        if low in ("exit", "quit", "выход"):
            print("Пока!")
            break
        if low == "presets":
            print(tools.execute("list_presets", {}, cfg))
            continue

        try:
            response = chat.send_message(user_input)
            response = run_function_calls(chat, response, cfg)
            print(f"\nАгент: {response.text}\n")
        except Exception as e:
            print(f"\n[Ошибка] {e}\n")


if __name__ == "__main__":
    main()
