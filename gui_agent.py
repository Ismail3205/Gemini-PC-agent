#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
gui_agent.py — desktop-версия Gemini PC Agent (окно, а не консоль).

Использует тот же движок, что и agent.py: tools.py и config.py переиспользуются
без изменений. Отличается только интерфейс — окно вместо консоли, и подтверждения
рискованных действий показываются модальным окном вместо input().

Запуск:        python gui_agent.py     (или run.bat)
Сборка в .exe: build_exe.bat
"""
import threading
import webbrowser
import tkinter as tk

import customtkinter as ctk

from google import genai
from google.genai import types

import config as cfgmod
import tools

MAX_STEPS_PER_TURN = 25
AISTUDIO_URL = "https://aistudio.google.com/apikey"

TOOL_FUNCTIONS = [
    tools.read_file,
    tools.write_file,
    tools.list_dir,
    tools.run_command,
    tools.list_presets,
    tools.run_preset,
]

ctk.set_appearance_mode("dark")
ctk.set_default_color_theme("blue")


class ConfirmDialog(ctk.CTkToplevel):
    """Модальное окно подтверждения рискованного действия агента."""

    def __init__(self, parent, description: str):
        super().__init__(parent)
        self.title("Подтверждение")
        self.geometry("460x220")
        self.resizable(False, False)
        self.result = False

        self.transient(parent)
        self.grab_set()
        self.protocol("WM_DELETE_WINDOW", self._on_deny)

        ctk.CTkLabel(
            self, text="Агент хочет выполнить действие:",
            font=("Segoe UI", 13, "bold"),
        ).pack(pady=(18, 6), padx=20, anchor="w")

        box = ctk.CTkTextbox(self, height=90, wrap="word")
        box.insert("1.0", description)
        box.configure(state="disabled")
        box.pack(padx=20, pady=(0, 10), fill="x")

        btn_frame = ctk.CTkFrame(self, fg_color="transparent")
        btn_frame.pack(pady=10)
        ctk.CTkButton(
            btn_frame, text="Разрешить", fg_color="#2fa572", hover_color="#248a5c",
            width=140, command=self._on_allow,
        ).pack(side="left", padx=8)
        ctk.CTkButton(
            btn_frame, text="Отклонить", fg_color="#c0392b", hover_color="#992e22",
            width=140, command=self._on_deny,
        ).pack(side="left", padx=8)

        self.after(50, self.focus_force)

    def _on_allow(self):
        self.result = True
        self.destroy()

    def _on_deny(self):
        self.result = False
        self.destroy()


class SettingsDialog(ctk.CTkToplevel):
    """Окно настроек — читает/пишет config.json через config.py."""

    def __init__(self, parent, cfg: dict, on_save):
        super().__init__(parent)
        self.title("Настройки")
        self.geometry("540x640")
        self.cfg = cfg
        self.on_save = on_save

        self.transient(parent)
        self.grab_set()

        scroll = ctk.CTkScrollableFrame(self)
        scroll.pack(fill="both", expand=True, padx=16, pady=(16, 8))

        ctk.CTkLabel(scroll, text="API-ключ Gemini", anchor="w").pack(fill="x", pady=(4, 2))
        self.api_key_entry = ctk.CTkEntry(scroll, show="*")
        self.api_key_entry.insert(0, cfg.get("api_key", ""))
        self.api_key_entry.pack(fill="x", pady=(0, 10))

        ctk.CTkLabel(scroll, text="Модель", anchor="w").pack(fill="x", pady=(4, 2))
        self.model_entry = ctk.CTkEntry(scroll)
        self.model_entry.insert(0, cfg.get("model", ""))
        self.model_entry.pack(fill="x", pady=(0, 10))

        self.confirm_commands_var = tk.BooleanVar(value=cfg.get("confirm_commands", True))
        ctk.CTkCheckBox(
            scroll, text="Подтверждать команды (run_command)",
            variable=self.confirm_commands_var,
        ).pack(anchor="w", pady=5)

        self.confirm_writes_var = tk.BooleanVar(value=cfg.get("confirm_writes", True))
        ctk.CTkCheckBox(
            scroll, text="Подтверждать запись файлов (write_file)",
            variable=self.confirm_writes_var,
        ).pack(anchor="w", pady=5)

        self.confirm_presets_var = tk.BooleanVar(value=cfg.get("confirm_presets", True))
        ctk.CTkCheckBox(
            scroll, text="Подтверждать запуск пресетов (run_preset)",
            variable=self.confirm_presets_var,
        ).pack(anchor="w", pady=5)

        self.logging_var = tk.BooleanVar(value=cfg.get("enable_logging", True))
        ctk.CTkCheckBox(
            scroll, text="Вести лог действий (agent_log.txt)",
            variable=self.logging_var,
        ).pack(anchor="w", pady=5)

        ctk.CTkLabel(scroll, text="Таймаут команды, сек", anchor="w").pack(fill="x", pady=(12, 2))
        self.timeout_entry = ctk.CTkEntry(scroll)
        self.timeout_entry.insert(0, str(cfg.get("command_timeout_sec", 60)))
        self.timeout_entry.pack(fill="x", pady=(0, 10))

        ctk.CTkLabel(scroll, text="Максимум символов в выводе", anchor="w").pack(fill="x", pady=(4, 2))
        self.max_output_entry = ctk.CTkEntry(scroll)
        self.max_output_entry.insert(0, str(cfg.get("max_output_chars", 4000)))
        self.max_output_entry.pack(fill="x", pady=(0, 10))

        ctk.CTkLabel(scroll, text="Системный промпт", anchor="w").pack(fill="x", pady=(4, 2))
        self.prompt_box = ctk.CTkTextbox(scroll, height=140, wrap="word")
        self.prompt_box.insert("1.0", cfg.get("system_prompt", ""))
        self.prompt_box.pack(fill="x", pady=(0, 10))

        note = ctk.CTkLabel(
            self,
            text="API-ключ, модель и системный промпт применятся после «Новый чат»\n"
                 "в главном окне (или после перезапуска). Остальное — сразу.",
            font=("Segoe UI", 11), text_color="gray60", justify="left",
        )
        note.pack(padx=16, pady=(0, 6), anchor="w")

        btn_frame = ctk.CTkFrame(self, fg_color="transparent")
        btn_frame.pack(pady=(0, 14))
        ctk.CTkButton(btn_frame, text="Сохранить", width=140, command=self._save).pack(side="left", padx=8)
        ctk.CTkButton(
            btn_frame, text="Отмена", width=140, fg_color="gray40", hover_color="gray30",
            command=self.destroy,
        ).pack(side="left", padx=8)

    def _save(self):
        self.cfg["api_key"] = self.api_key_entry.get().strip()
        self.cfg["model"] = self.model_entry.get().strip() or self.cfg["model"]
        self.cfg["confirm_commands"] = bool(self.confirm_commands_var.get())
        self.cfg["confirm_writes"] = bool(self.confirm_writes_var.get())
        self.cfg["confirm_presets"] = bool(self.confirm_presets_var.get())
        self.cfg["enable_logging"] = bool(self.logging_var.get())

        try:
            self.cfg["command_timeout_sec"] = int(self.timeout_entry.get().strip())
        except ValueError:
            pass
        try:
            self.cfg["max_output_chars"] = int(self.max_output_entry.get().strip())
        except ValueError:
            pass

        self.cfg["system_prompt"] = self.prompt_box.get("1.0", "end").strip()
        cfgmod.save_config(self.cfg)
        self.on_save(self.cfg)
        self.destroy()


class ApiKeyDialog(ctk.CTkToplevel):
    """Первый запуск — просим API-ключ, без него агент бесполезен."""

    def __init__(self, parent, on_saved):
        super().__init__(parent)
        self.title("Нужен API-ключ")
        self.geometry("460x240")
        self.resizable(False, False)
        self.on_saved = on_saved

        self.transient(parent)
        self.grab_set()

        ctk.CTkLabel(
            self, text="Вставь API-ключ Gemini из Google AI Studio",
            font=("Segoe UI", 13, "bold"), wraplength=400,
        ).pack(pady=(24, 4), padx=20)

        link = ctk.CTkLabel(self, text=AISTUDIO_URL, text_color="#5eb3f6", cursor="hand2")
        link.pack(pady=(0, 14))
        link.bind("<Button-1>", lambda e: webbrowser.open(AISTUDIO_URL))

        self.entry = ctk.CTkEntry(self, width=360, show="*")
        self.entry.pack(pady=4)
        self.entry.bind("<Return>", lambda e: self._save())
        self.after(100, self.entry.focus_force)

        ctk.CTkButton(self, text="Сохранить и начать", command=self._save).pack(pady=18)

    def _save(self):
        key = self.entry.get().strip()
        if not key:
            return
        self.on_saved(key)
        self.destroy()


class AgentApp(ctk.CTk):
    def __init__(self):
        super().__init__()
        self.title("Gemini PC Agent")
        self.geometry("860x660")
        self.minsize(560, 420)

        self.cfg = cfgmod.load_config()
        tools.ensure_example_presets()
        tools.set_confirm_handler(self.gui_confirm_handler)

        self.chat = None
        self._client = None  # ссылка обязательна: см. комментарий в _init_chat_session_worker
        self.busy = False
        self.connecting = False

        self._build_ui()

        if not cfgmod.get_api_key(self.cfg):
            self.after(200, self._show_api_key_dialog)
        else:
            self.after(200, self._init_chat_session)

    # ---------- UI ----------

    def _build_ui(self):
        header = ctk.CTkFrame(self, height=48, corner_radius=0)
        header.pack(fill="x")

        ctk.CTkLabel(
            header, text="Gemini PC Agent", font=("Segoe UI", 16, "bold"),
        ).pack(side="left", padx=16, pady=10)

        self.status_label = ctk.CTkLabel(
            header, text="", font=("Segoe UI", 11), text_color="gray60",
        )
        self.status_label.pack(side="left", padx=(0, 10))

        ctk.CTkButton(
            header, text="Настройки", width=100, command=self.open_settings,
        ).pack(side="right", padx=(6, 16), pady=8)
        ctk.CTkButton(
            header, text="Новый чат", width=100, fg_color="gray40", hover_color="gray30",
            command=self.new_chat,
        ).pack(side="right", padx=6, pady=8)

        self.transcript = ctk.CTkTextbox(
            self, wrap="word", state="disabled", font=("Segoe UI", 13),
        )
        self.transcript.pack(fill="both", expand=True, padx=12, pady=12)
        try:
            self.transcript.tag_config("user", foreground="#5eb3f6")
            self.transcript.tag_config("agent", foreground="#e8e8e8")
            self.transcript.tag_config("tool", foreground="#8a8a8a")
            self.transcript.tag_config("error", foreground="#e05656")
            self.transcript.tag_config("system", foreground="#f2c14e")
        except Exception:
            pass  # если эта версия CTkTextbox не поддерживает теги — покажем без цвета

        input_row = ctk.CTkFrame(self, fg_color="transparent")
        input_row.pack(fill="x", padx=12, pady=(0, 12))

        self.input_box = ctk.CTkTextbox(input_row, height=64, wrap="word", font=("Segoe UI", 13))
        self.input_box.pack(side="left", fill="both", expand=True, padx=(0, 8))
        self.input_box.bind("<Return>", self._on_enter_key)

        self.send_button = ctk.CTkButton(
            input_row, text="Отправить", width=110, command=self.send_message,
        )
        self.send_button.pack(side="right", fill="y")

        self._append_system(
            "Опиши задачу обычным текстом. Рискованные действия агента будут "
            "спрашивать подтверждение всплывающим окном. Enter — отправить, "
            "Shift+Enter — перенос строки."
        )

    def _on_enter_key(self, event):
        if event.state & 0x0001:  # Shift зажат — обычный перенос строки
            return None
        self.send_message()
        return "break"

    # ---------- запуск сессии ----------

    def _show_api_key_dialog(self):
        ApiKeyDialog(self, self._on_api_key_saved)

    def _on_api_key_saved(self, key: str):
        self.cfg["api_key"] = key
        cfgmod.save_config(self.cfg)
        self._init_chat_session()

    def _init_chat_session(self):
        """Подключение идёт в фоновом потоке, чтобы не подвешивать окно на время сети."""
        if self.connecting:
            return
        self.connecting = True
        self.status_label.configure(text="подключение...")
        threading.Thread(target=self._init_chat_session_worker, daemon=True).start()

    def _init_chat_session_worker(self):
        cfg_snapshot = self.cfg
        try:
            client = genai.Client(api_key=cfgmod.get_api_key(cfg_snapshot))
            chat_config = types.GenerateContentConfig(
                system_instruction=cfg_snapshot["system_prompt"],
                tools=TOOL_FUNCTIONS,
                automatic_function_calling=types.AutomaticFunctionCallingConfig(disable=True),
            )
            chat = client.chats.create(model=cfg_snapshot["model"], config=chat_config)
            model_name = cfg_snapshot["model"]

            def on_success():
                # ВАЖНО: держим client в self, не только chat. Если этого не сделать,
                # client — локальная переменная, теряющая последнюю ссылку сразу после
                # возврата из этой функции; сборщик мусора закрывает его httpx-транспорт,
                # и следующий chat.send_message() падает с "client has been closed",
                # даже если self.chat всё ещё жив (известное поведение google-genai:
                # https://github.com/googleapis/python-genai/issues/1763).
                self._client = client
                self.chat = chat
                self.connecting = False
                self.status_label.configure(text=f"модель: {model_name}")
                self._append_system(f"Готов к работе. Модель: {model_name}")

            self.after(0, on_success)
        except Exception as e:
            msg = str(e)

            def on_failure():
                self.connecting = False
                self.status_label.configure(text="ошибка подключения")
                self._append_error(
                    f"Не удалось подключиться к модели: {msg}\n"
                    f"Проверь API-ключ и имя модели в Настройках."
                )

            self.after(0, on_failure)

    def new_chat(self):
        self._init_chat_session()

    # ---------- отправка сообщений ----------

    def send_message(self, event=None):
        if self.busy:
            return
        text = self.input_box.get("1.0", "end").strip()
        if not text:
            return
        if self.chat is None:
            self._append_error("Сессия не готова — проверь API-ключ и модель в Настройках.")
            return

        self.input_box.delete("1.0", "end")
        self._append_user(text)
        self.busy = True
        self.send_button.configure(state="disabled", text="...")
        threading.Thread(target=self._worker_send, args=(text,), daemon=True).start()

    def _worker_send(self, text: str):
        try:
            response = self.chat.send_message(text)
            response = self._run_function_calls(response)
            final_text = response.text
            self.after(0, lambda: self._append_agent(final_text))
        except Exception as e:
            msg = str(e)
            self.after(0, lambda: self._append_error(msg))
        finally:
            self.after(0, self._on_worker_done)

    def _on_worker_done(self):
        self.busy = False
        self.send_button.configure(state="normal", text="Отправить")

    def _run_function_calls(self, response):
        """Выполняется в фоновом потоке. Крутится, пока модель просит вызвать инструменты."""
        steps = 0
        while getattr(response, "function_calls", None):
            steps += 1
            if steps > MAX_STEPS_PER_TURN:
                self.after(0, lambda: self._append_system(
                    f"Больше {MAX_STEPS_PER_TURN} вызовов подряд — останавливаюсь, чтобы не зациклиться."
                ))
                break

            response_parts = []
            for fc in response.function_calls:
                call_args = dict(fc.args) if fc.args else {}
                self.after(0, lambda n=fc.name, a=call_args: self._append_tool_call(n, a))
                result = tools.execute(fc.name, call_args, self.cfg)
                self.after(0, lambda n=fc.name, r=result: self._append_tool_result(n, r))
                response_parts.append(
                    types.Part.from_function_response(name=fc.name, response={"result": result})
                )

            response = self.chat.send_message(response_parts)
        return response

    def gui_confirm_handler(self, description: str) -> bool:
        """Вызывается из фонового потока (через tools.execute). Показывает модальное
        окно на главном потоке и блокирует ФОНОВЫЙ поток (не GUI) до ответа."""
        result_holder = {}
        done = threading.Event()

        def show():
            dlg = ConfirmDialog(self, description)
            self.wait_window(dlg)
            result_holder["value"] = dlg.result
            done.set()

        self.after(0, show)
        done.wait()
        return result_holder.get("value", False)

    # ---------- настройки ----------

    def open_settings(self):
        SettingsDialog(self, dict(self.cfg), self._on_settings_saved)

    def _on_settings_saved(self, new_cfg: dict):
        self.cfg = new_cfg
        self._append_system("Настройки сохранены.")

    # ---------- вывод в транскрипт ----------

    def _append(self, prefix: str, text: str, tag: str):
        self.transcript.configure(state="normal")
        self.transcript.insert("end", f"{prefix}\n", tag)
        self.transcript.insert("end", f"{text}\n\n", tag)
        self.transcript.configure(state="disabled")
        self.transcript.see("end")

    def _append_user(self, text):
        self._append("Вы", text, "user")

    def _append_agent(self, text):
        self._append("Агент", text or "(пустой ответ)", "agent")

    def _append_tool_call(self, name, args):
        self._append(f"-> {name}", str(args), "tool")

    def _append_tool_result(self, name, result):
        preview = result if len(result) < 400 else result[:400] + "..."
        self._append(f"<- {name}", preview, "tool")

    def _append_system(self, text):
        self._append("Система", text, "system")

    def _append_error(self, text):
        self._append("Ошибка", text, "error")


def main():
    app = AgentApp()
    app.mainloop()


if __name__ == "__main__":
    main()
