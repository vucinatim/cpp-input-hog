"""
InputHog Control — GUI for testing kernel-mode mouse injection.
"""

import sys
import threading
import time
import traceback
import json
import os
from dataclasses import asdict, is_dataclass
from enum import Enum
from pathlib import Path

import tkinter as tk
from tkinter import ttk, messagebox

try:
    from backend_factory import create_backend
    from movements import test_square, test_circle, move
except ModuleNotFoundError:
    from controller.backend_factory import create_backend
    from controller.movements import test_square, test_circle, move

try:
    from agent.loop import AgentLoop
    from agent.sensors import ObservationBuilder
    from agent.rule_planner import RulePlanner
    from agent.llm_planner_stub import LLMPlannerStub
    from agent.gemini_planner import GeminiPlanner
    from agent.executor import get_configured_max_actions_per_second
    from agent.env_loader import load_env_once
except ModuleNotFoundError:
    from controller.agent.loop import AgentLoop
    from controller.agent.sensors import ObservationBuilder
    from controller.agent.rule_planner import RulePlanner
    from controller.agent.llm_planner_stub import LLMPlannerStub
    from controller.agent.gemini_planner import GeminiPlanner
    from controller.agent.executor import get_configured_max_actions_per_second
    from controller.agent.env_loader import load_env_once

try:
    import mss
    from PIL import Image, ImageTk

    _STREAM_AVAILABLE = True
    _STREAM_IMPORT_ERROR = ""
except ModuleNotFoundError as exc:
    mss = None
    Image = None
    ImageTk = None
    _STREAM_AVAILABLE = False
    _STREAM_IMPORT_ERROR = str(exc)

# Log file for debugging (next to exe, or current dir)
def _log_path() -> Path:
    if getattr(sys, "frozen", False):
        return Path(sys.executable).parent / "inputhog_debug.log"
    return Path.cwd() / "inputhog_debug.log"

def _log(msg: str) -> None:
    try:
        with open(_log_path(), "a", encoding="utf-8") as f:
            f.write(msg + "\n")
    except Exception:
        pass

def _excepthook(exc_type, exc_value, exc_tb):
    tb = "".join(traceback.format_exception(exc_type, exc_value, exc_tb))
    _log(f"Uncaught exception:\n{tb}")
    sys.__excepthook__(exc_type, exc_value, exc_tb)

sys.excepthook = _excepthook
load_env_once()


def _fmt_ntstatus(status: int) -> str:
    return f"0x{status & 0xFFFFFFFF:08X}"


def _jsonable(value):
    if isinstance(value, Enum):
        return value.value
    if is_dataclass(value):
        return _jsonable(asdict(value))
    if isinstance(value, dict):
        return {str(k): _jsonable(v) for k, v in value.items()}
    if isinstance(value, (list, tuple)):
        return [_jsonable(v) for v in value]
    return value


class InputHogApp:
    def __init__(self):
        self.root = tk.Tk()
        self.root.title("InputHog Control")
        self.root.geometry("620x900")
        self.root.resizable(True, True)
        self.root.minsize(520, 700)
        self._ui_alive = True

        self.root.grid_rowconfigure(0, weight=1)
        self.root.grid_columnconfigure(0, weight=1)
        self._canvas = tk.Canvas(self.root, highlightthickness=0, borderwidth=0)
        self._canvas.grid(row=0, column=0, sticky="nsew")
        self._vscroll = ttk.Scrollbar(self.root, orient=tk.VERTICAL, command=self._canvas.yview)
        self._vscroll.grid(row=0, column=1, sticky="ns")
        self._canvas.configure(yscrollcommand=self._vscroll.set)
        self.content = ttk.Frame(self._canvas)
        self._canvas_window = self._canvas.create_window((0, 0), window=self.content, anchor="nw")
        self.content.bind("<Configure>", self._on_content_configure)
        self._canvas.bind("<Configure>", self._on_canvas_configure)

        self.client = create_backend()
        self.connected = False
        self.error_count = 0
        self.last_move = (0, 0)
        self._last_error_msg = ""
        self._busy = False
        self._streaming = False
        self._stream_stop_event = threading.Event()
        self._stream_thread = None
        self._stream_photo = None
        self._agent_planner_var = tk.StringVar(value="rule")
        self._default_agent_goal = (
            "Keyboard-only mission on macOS.\n"
            "Use only hotkey/type/wait actions.\n"
            "1) Press Cmd+Space.\n"
            "2) Type Terminal and press Enter.\n"
            "3) Wait 500ms.\n"
            "4) Type: mkdir -p ~/Desktop/KeyboardAgentDemo && "
            "printf \"created by InputHog agent\\n\" > ~/Desktop/KeyboardAgentDemo/proof.txt\n"
            "5) Press Enter.\n"
            "6) Wait 300ms.\n"
            "7) Type: open ~/Desktop/KeyboardAgentDemo\n"
            "8) Press Enter.\n"
            "Stop."
        )
        self._agent_steps_var = tk.StringVar(value="1")
        self._agent_last_log_file = ""
        self._agent_max_actions_per_second = get_configured_max_actions_per_second()
        self._agent_cooldown_ms = int(round(1000.0 / max(1.0, self._agent_max_actions_per_second)))

        self._build_ui()
        self._check_connection()

    def _build_ui(self) -> None:
        pad = {"padx": 12, "pady": 6}

        # Status
        status_frame = ttk.LabelFrame(self.content, text="Status", padding=8)
        status_frame.pack(fill=tk.X, **pad)
        status_row = ttk.Frame(status_frame)
        status_row.pack(fill=tk.X)
        self.status_label = ttk.Label(status_row, text="Checking...")
        self.status_label.pack(side=tk.LEFT)
        self.btn_refresh = ttk.Button(status_row, text="Refresh", command=self._check_connection, width=8)
        self.btn_refresh.pack(side=tk.RIGHT)
        self.driver_label = ttk.Label(status_frame, text="", foreground="gray")
        self.driver_label.pack(anchor=tk.W)
        self.status_detail_label = ttk.Label(status_frame, text="", foreground="gray", wraplength=300, justify=tk.LEFT)
        self.status_detail_label.pack(anchor=tk.W)

        # Test buttons
        test_frame = ttk.LabelFrame(self.content, text="Test Patterns", padding=8)
        test_frame.pack(fill=tk.X, **pad)
        btn_frame = ttk.Frame(test_frame)
        btn_frame.pack(fill=tk.X)
        self.btn_square = ttk.Button(btn_frame, text="Test Square", command=self._on_test_square)
        self.btn_square.pack(side=tk.LEFT, padx=(0, 6))
        self.btn_circle = ttk.Button(btn_frame, text="Test Circle", command=self._on_test_circle)
        self.btn_circle.pack(side=tk.LEFT)

        # Custom move
        move_frame = ttk.LabelFrame(self.content, text="Custom Move", padding=8)
        move_frame.pack(fill=tk.X, **pad)
        row = ttk.Frame(move_frame)
        row.pack(fill=tk.X)
        ttk.Label(row, text="X:").pack(side=tk.LEFT, padx=(0, 4))
        self.entry_x = ttk.Entry(row, width=8)
        self.entry_x.pack(side=tk.LEFT, padx=(0, 12))
        self.entry_x.insert(0, "50")
        ttk.Label(row, text="Y:").pack(side=tk.LEFT, padx=(0, 4))
        self.entry_y = ttk.Entry(row, width=8)
        self.entry_y.pack(side=tk.LEFT, padx=(0, 12))
        self.entry_y.insert(0, "50")
        self.btn_move = ttk.Button(row, text="Move", command=self._on_custom_move)
        self.btn_move.pack(side=tk.LEFT)

        # Feedback
        fb_frame = ttk.Frame(self.content)
        fb_frame.pack(fill=tk.X, **pad)
        self.fb_label = ttk.Label(fb_frame, text="Last: —  |  Errors: 0")
        self.fb_label.pack(anchor=tk.W)

        # Vision stream
        vision_frame = ttk.LabelFrame(self.content, text="Vision Stream (5 FPS)", padding=8)
        vision_frame.pack(fill=tk.X, **pad)
        vision_ctrl_row = ttk.Frame(vision_frame)
        vision_ctrl_row.pack(fill=tk.X, pady=(0, 6))
        self.btn_stream_start = ttk.Button(vision_ctrl_row, text="Start Stream", command=self._start_stream)
        self.btn_stream_start.pack(side=tk.LEFT)
        self.btn_stream_stop = ttk.Button(vision_ctrl_row, text="Stop", command=self._stop_stream, state=tk.DISABLED)
        self.btn_stream_stop.pack(side=tk.LEFT, padx=(6, 0))
        self.stream_status_label = ttk.Label(vision_ctrl_row, text="Stopped", foreground="gray")
        self.stream_status_label.pack(side=tk.RIGHT)

        self.stream_preview = ttk.Label(
            vision_frame,
            text="Preview unavailable",
            relief=tk.SUNKEN,
            anchor=tk.CENTER,
            justify=tk.CENTER,
        )
        self.stream_preview.pack(fill=tk.X)

        if not _STREAM_AVAILABLE:
            self.btn_stream_start.config(state=tk.DISABLED)
            self.stream_status_label.config(text="Unavailable", foreground="red")
            self.stream_preview.config(
                text=(
                    "Install stream dependencies:\n"
                    "pip install -r requirements.txt\n"
                    f"Missing: {_STREAM_IMPORT_ERROR}"
                )
            )

        # Agent MVP
        agent_frame = ttk.LabelFrame(self.content, text="Agent MVP", padding=8)
        agent_frame.pack(fill=tk.X, **pad)

        agent_row_goal = ttk.Frame(agent_frame)
        agent_row_goal.pack(fill=tk.X, pady=(0, 6))
        ttk.Label(agent_row_goal, text="Goal:").pack(anchor=tk.W)
        goal_text_row = ttk.Frame(agent_row_goal)
        goal_text_row.pack(fill=tk.X, pady=(2, 0))
        self.agent_goal_text = tk.Text(goal_text_row, height=5, wrap=tk.WORD, font=("Menlo", 9))
        self.agent_goal_text.pack(side=tk.LEFT, fill=tk.BOTH, expand=True)
        self.agent_goal_text.insert("1.0", self._default_agent_goal)
        self.agent_goal_scroll = ttk.Scrollbar(goal_text_row, orient=tk.VERTICAL, command=self.agent_goal_text.yview)
        self.agent_goal_scroll.pack(side=tk.RIGHT, fill=tk.Y)
        self.agent_goal_text.configure(yscrollcommand=self.agent_goal_scroll.set)

        agent_row_planner = ttk.Frame(agent_frame)
        agent_row_planner.pack(fill=tk.X, pady=(0, 6))
        ttk.Label(agent_row_planner, text="Planner:").pack(side=tk.LEFT, padx=(0, 4))
        self.agent_planner_combo = ttk.Combobox(
            agent_row_planner,
            textvariable=self._agent_planner_var,
            values=("rule", "gemini", "llm-stub"),
            state="readonly",
            width=12,
        )
        self.agent_planner_combo.pack(side=tk.LEFT)
        ttk.Label(agent_row_planner, text="Steps:").pack(side=tk.LEFT, padx=(10, 4))
        self.agent_steps_spinbox = ttk.Spinbox(
            agent_row_planner,
            from_=1,
            to=20,
            textvariable=self._agent_steps_var,
            width=5,
            justify=tk.RIGHT,
        )
        self.agent_steps_spinbox.pack(side=tk.LEFT)

        self.agent_status_label = ttk.Label(agent_row_planner, text="Idle", foreground="gray")
        self.agent_status_label.pack(side=tk.RIGHT)

        agent_row_buttons = ttk.Frame(agent_frame)
        agent_row_buttons.pack(fill=tk.X, pady=(0, 6))
        self.btn_agent_sense = ttk.Button(agent_row_buttons, text="Sense", command=self._on_agent_sense)
        self.btn_agent_sense.pack(side=tk.LEFT)
        self.btn_agent_plan = ttk.Button(agent_row_buttons, text="Plan", command=self._on_agent_plan)
        self.btn_agent_plan.pack(side=tk.LEFT, padx=(6, 0))
        self.btn_agent_step = ttk.Button(agent_row_buttons, text="Run Step", command=self._on_agent_step)
        self.btn_agent_step.pack(side=tk.LEFT, padx=(6, 0))

        self.agent_log_label = ttk.Label(agent_frame, text="Log: (not run yet)", foreground="gray", wraplength=400, justify=tk.LEFT)
        self.agent_log_label.pack(anchor=tk.W)
        self.agent_cooldown_label = ttk.Label(
            agent_frame,
            text=self._format_agent_cooldown_text(),
            foreground="gray",
            wraplength=400,
            justify=tk.LEFT,
        )
        self.agent_cooldown_label.pack(anchor=tk.W)

        self.agent_output = tk.Text(agent_frame, height=12, wrap=tk.WORD, state=tk.DISABLED, font=("Menlo", 9))
        self.agent_output.pack(fill=tk.X)
        self._set_agent_output(
            "Agent ready",
            {
                "planner": self._agent_planner_var.get(),
                "planners_available": ["rule", "gemini", "llm-stub"],
                "gemini_api_key_configured": bool(os.getenv("GEMINI_API_KEY", "").strip()),
                "example_goal": self._get_agent_goal(),
                "actions_supported_now": ["move", "wait", "click", "open_folder", "type", "hotkey"],
                "actions_stubbed": [],
                "cooldown_ms_per_action": self._agent_cooldown_ms,
            },
        )

        # Instructions (when disconnected)
        self.help_text = tk.Text(self.content, height=5, wrap=tk.WORD, state=tk.DISABLED, font=("Segoe UI", 9))
        self.help_text.pack(fill=tk.X, **pad)

    def _on_content_configure(self, _event=None) -> None:
        if not self._ui_alive:
            return
        self._canvas.configure(scrollregion=self._canvas.bbox("all"))

    def _on_canvas_configure(self, event) -> None:
        if not self._ui_alive:
            return
        self._canvas.itemconfigure(self._canvas_window, width=event.width)

    def _safe_after(self, fn) -> None:
        if not self._ui_alive:
            return
        try:
            self.root.after(0, fn)
        except tk.TclError:
            pass

    def _check_connection(self) -> None:
        if self._busy:
            return
        if self.client.is_open():
            self.client.close()
        self.connected = self.client.open()
        if not self.connected:
            err = self.client.get_last_error()
            _log(f"Connection failed: {self.client.format_error(err)}")
        self._update_status()
        self._update_help()

    def _refresh_driver_status(self) -> None:
        self.driver_label.config(text=f"Backend: {self.client.backend_name}")
        status = self.client.get_status()
        if status is None:
            if self.connected:
                err = self.client.get_last_error()
                msg = self.client.format_error(err)
                self.status_detail_label.config(text=f"Status query failed: {msg}")
                _log(f"Status query failed: {msg}")
            else:
                self.status_detail_label.config(text="")
            return

        if status.get("backend") == "windows":
            details = (
                f"Status v{status['version']} | Injection: "
                f"{'ready' if status['injection_initialized'] else 'not ready'} | "
                f"Callback: {'found' if status['callback_found'] else 'missing'}\n"
                f"Requests: {status['total_requests']} total, {status['failed_requests']} failed\n"
                f"Init: {_fmt_ntstatus(status['last_init_status'])} | "
                f"Last inject: {_fmt_ntstatus(status['last_inject_status'])}"
            )
            self.status_detail_label.config(text=details)
            return

        lines = []
        for key, value in status.items():
            lines.append(f"{key}: {value}")
        self.status_detail_label.config(text="\n".join(lines))

    def _update_status(self) -> None:
        self._refresh_driver_status()
        if self.connected:
            self.status_label.config(text="● Connected", foreground="green")
            self.btn_square.config(state=tk.NORMAL)
            self.btn_circle.config(state=tk.NORMAL)
            self.btn_move.config(state=tk.NORMAL)
        else:
            self.status_label.config(text="● Disconnected", foreground="red")
            self.btn_square.config(state=tk.DISABLED)
            self.btn_circle.config(state=tk.DISABLED)
            self.btn_move.config(state=tk.DISABLED)

    def _update_help(self) -> None:
        self.help_text.config(state=tk.NORMAL)
        self.help_text.delete(1.0, tk.END)
        if not self.connected:
            lines = self.client.get_help_lines()
            self.help_text.insert(tk.END, "\n".join(lines))
        self.help_text.config(state=tk.DISABLED)

    def _update_feedback(self, dx: int, dy: int, ok: bool, error_code: int = 0) -> None:
        self.last_move = (dx, dy)
        if not ok:
            self.error_count += 1
            msg = self.client.format_error(error_code)
            if msg != self._last_error_msg:
                self._last_error_msg = msg
                _log(f"Move failed: ({dx},{dy}) -> {msg} (code {error_code})")
            self.fb_label.config(text=f"Last: ({dx}, {dy})  |  Errors: {self.error_count}\n{msg}")
        else:
            self._last_error_msg = ""
            self.fb_label.config(text=f"Last: ({dx}, {dy})  |  Errors: {self.error_count}")

    def _update_stream_frame(self, frame) -> None:
        if not self._streaming or not _STREAM_AVAILABLE or not self._ui_alive:
            return
        try:
            photo = ImageTk.PhotoImage(frame)
            self._stream_photo = photo
            self.stream_preview.config(image=photo, text="")
            self.stream_status_label.config(text="Running", foreground="green")
        except tk.TclError:
            pass

    def _on_stream_stopped(self, error_message: str = "") -> None:
        self._streaming = False
        self.btn_stream_stop.config(state=tk.DISABLED)
        if _STREAM_AVAILABLE:
            self.btn_stream_start.config(state=tk.NORMAL)
        if error_message:
            self.stream_status_label.config(text="Error", foreground="red")
            self.stream_preview.config(image="", text=f"Stream error:\n{error_message}")
            self._stream_photo = None
        elif _STREAM_AVAILABLE:
            self.stream_status_label.config(text="Stopped", foreground="gray")

    def _start_stream(self) -> None:
        if self._streaming:
            return
        if not _STREAM_AVAILABLE:
            messagebox.showerror("Unavailable", "Stream dependencies are not installed.")
            return

        self._stream_stop_event.clear()
        self._streaming = True
        self.btn_stream_start.config(state=tk.DISABLED)
        self.btn_stream_stop.config(state=tk.NORMAL)
        self.stream_status_label.config(text="Starting...", foreground="gray")

        def worker():
            error_message = ""
            try:
                with mss.mss() as sct:
                    monitor = sct.monitors[0]
                    while not self._stream_stop_event.is_set() and self._ui_alive:
                        tick = time.time()
                        shot = sct.grab(monitor)
                        frame = Image.frombytes("RGB", shot.size, shot.rgb)
                        frame.thumbnail((400, 220))
                        self._safe_after(lambda img=frame: self._update_stream_frame(img))
                        elapsed = time.time() - tick
                        wait_for = max(0.0, 0.2 - elapsed)
                        if self._stream_stop_event.wait(wait_for):
                            break
            except Exception as exc:
                error_message = str(exc)
                _log(f"Stream error:\n{traceback.format_exc()}")
            finally:
                self._safe_after(lambda msg=error_message: self._on_stream_stopped(msg))

        self._stream_thread = threading.Thread(target=worker, daemon=True)
        self._stream_thread.start()

    def _stop_stream(self) -> None:
        if not self._streaming:
            return
        self.stream_status_label.config(text="Stopping...", foreground="gray")
        self._stream_stop_event.set()

    def _set_agent_controls_enabled(self, enabled: bool) -> None:
        state = tk.NORMAL if enabled else tk.DISABLED
        self.agent_goal_text.config(state=state)
        self.agent_planner_combo.config(state="readonly" if enabled else tk.DISABLED)
        self.agent_steps_spinbox.config(state=state)
        self.btn_agent_sense.config(state=state)
        self.btn_agent_plan.config(state=state)
        self.btn_agent_step.config(state=state)

    def _set_agent_output(self, title: str, payload) -> None:
        self.agent_output.config(state=tk.NORMAL)
        self.agent_output.delete(1.0, tk.END)
        rendered = json.dumps(_jsonable(payload), indent=2, ensure_ascii=True)
        self.agent_output.insert(tk.END, f"{title}\n{rendered}")
        self.agent_output.config(state=tk.DISABLED)

    def _get_agent_goal(self) -> str:
        return self.agent_goal_text.get("1.0", tk.END).strip()

    def _format_agent_cooldown_text(self) -> str:
        return (
            f"Cooldown: {self._agent_cooldown_ms} ms/action"
            f" ({self._agent_max_actions_per_second:.1f} actions/sec)"
        )

    def _update_agent_cooldown(self, max_actions_per_second: float, cooldown_ms: int) -> None:
        self._agent_max_actions_per_second = float(max_actions_per_second)
        self._agent_cooldown_ms = int(cooldown_ms)
        self.agent_cooldown_label.config(text=self._format_agent_cooldown_text())

    def _get_selected_planner(self):
        selected = self._agent_planner_var.get().strip().lower()
        if selected == "gemini":
            return GeminiPlanner()
        if selected == "llm-stub":
            return LLMPlannerStub()
        return RulePlanner()

    def _get_agent_steps(self) -> int | None:
        try:
            steps = int(self._agent_steps_var.get())
        except ValueError:
            messagebox.showerror("Invalid Steps", "Steps must be an integer between 1 and 20.")
            return None
        if steps < 1 or steps > 20:
            messagebox.showerror("Invalid Steps", "Steps must be between 1 and 20.")
            return None
        return steps

    def _ensure_connected(self, action_name: str) -> bool:
        if self.client.is_open():
            self.connected = True
            return True
        self._check_connection()
        if self.connected:
            return True
        messagebox.showerror("Not Connected", f"Cannot {action_name}: backend not available. See instructions below.")
        return False

    def _run_agent_task(self, task_name: str, task_fn, on_success) -> None:
        if self._busy:
            return

        self._busy = True
        self.btn_refresh.config(state=tk.DISABLED)
        self.btn_square.config(state=tk.DISABLED)
        self.btn_circle.config(state=tk.DISABLED)
        self.btn_move.config(state=tk.DISABLED)
        self._set_agent_controls_enabled(False)
        self.agent_status_label.config(
            text=f"{task_name}... ({self._agent_cooldown_ms}ms cooldown)",
            foreground="gray",
        )

        def worker():
            try:
                result = task_fn()
                self._safe_after(lambda res=result: on_success(res))
            except NotImplementedError as exc:
                self._safe_after(
                    lambda m=f"{exc}\nTip: use planner 'rule' to run executable steps right now.": self._on_agent_error(
                        task_name, m
                    )
                )
            except Exception as exc:
                tb = traceback.format_exc()
                _log(f"Agent task error:\n{tb}")
                self._safe_after(lambda m=str(exc): self._on_agent_error(task_name, m))
            finally:
                self._safe_after(self._on_agent_done)

        threading.Thread(target=worker, daemon=True).start()

    def _on_agent_done(self) -> None:
        self._busy = False
        self.connected = self.client.is_open()
        self.btn_refresh.config(state=tk.NORMAL)
        self._set_agent_controls_enabled(True)
        self._update_status()

    def _on_agent_error(self, task_name: str, error_message: str) -> None:
        self.agent_status_label.config(text="Error", foreground="red")
        payload = {"error": error_message}
        if "Gemini planning failed" in error_message:
            payload["hint"] = "See controller/logs/agent_llm_events.jsonl for raw primary/repair responses."
        self._set_agent_output(f"{task_name} error", payload)

    def _on_agent_sense(self) -> None:
        def task():
            observer = ObservationBuilder(self.client)
            return observer.sense()

        def on_success(observation):
            self.agent_status_label.config(text="Sense complete", foreground="green")
            self._set_agent_output("Sense result", {"observation": observation})

        self._run_agent_task("Sense", task, on_success)

    def _on_agent_plan(self) -> None:
        goal = self._get_agent_goal()
        if not goal:
            messagebox.showerror("Goal Required", "Enter a goal for planning.")
            return

        def task():
            observer = ObservationBuilder(self.client).sense()
            planner = self._get_selected_planner()
            plan = planner.plan(goal, observer)
            return {
                "observation": observer,
                "plan": plan,
                "planner": planner.name,
            }

        def on_success(payload):
            self.agent_status_label.config(text="Plan complete", foreground="green")
            self._set_agent_output("Plan result", payload)

        self._run_agent_task("Plan", task, on_success)

    def _on_agent_step(self) -> None:
        goal = self._get_agent_goal()
        if not goal:
            messagebox.showerror("Goal Required", "Enter a goal for execution.")
            return
        steps = self._get_agent_steps()
        if steps is None:
            return
        if not self._ensure_connected("run agent step"):
            return

        def task():
            planner = self._get_selected_planner()
            loop = AgentLoop(backend=self.client, planner=planner)
            step_results = []
            for _ in range(steps):
                step = loop.run_step(goal)
                step_results.append(step)
                if not step.ok:
                    break
            return {
                "planner": planner.name,
                "steps_requested": steps,
                "steps_completed": len(step_results),
                "all_ok": all(step.ok for step in step_results),
                "step_results": step_results,
                "backend_connected": self.client.is_open(),
            }

        def on_success(payload):
            step_results = payload["step_results"]
            last = step_results[-1]
            self._agent_last_log_file = last.log_file
            self.agent_log_label.config(text=f"Log: {self._agent_last_log_file}")
            self._update_agent_cooldown(last.max_actions_per_second, last.cooldown_ms)
            if payload["all_ok"]:
                self.agent_status_label.config(text="Step(s) succeeded", foreground="green")
            else:
                self.agent_status_label.config(text="Step failed", foreground="red")
            self._set_agent_output("Run step result", payload)

        self._run_agent_task("Run Step", task, on_success)

    def _run_in_thread(self, fn, *args, **kwargs) -> None:
        if self._busy:
            return
        self._busy = True
        self.btn_refresh.config(state=tk.DISABLED)
        self.btn_square.config(state=tk.DISABLED)
        self.btn_circle.config(state=tk.DISABLED)
        self.btn_move.config(state=tk.DISABLED)
        self._set_agent_controls_enabled(False)

        def worker():
            try:
                fn(*args, **kwargs)
            except Exception as e:
                tb = traceback.format_exc()
                _log(f"Thread error:\n{tb}")
                err_msg = f"{e}\n\nSee inputhog_debug.log for full traceback."
                self.root.after(0, lambda m=err_msg: messagebox.showerror("Error", m))
            finally:
                self.root.after(0, self._on_thread_done)

        threading.Thread(target=worker, daemon=True).start()

    def _on_thread_done(self) -> None:
        self._busy = False
        self.btn_refresh.config(state=tk.NORMAL)
        if self.connected:
            self.btn_square.config(state=tk.NORMAL)
            self.btn_circle.config(state=tk.NORMAL)
            self.btn_move.config(state=tk.NORMAL)
            self._refresh_driver_status()
        self._set_agent_controls_enabled(True)

    def _on_test_square(self) -> None:
        if not self._ensure_connected("run square test"):
            return

        def do():
            def on_move(dx, dy, ok, err=0):
                self.root.after(0, lambda d=dx, e=dy, o=ok, r=err: self._update_feedback(d, e, o, r))
            test_square(self.client, size=50, delay_ms=30, on_move=on_move)

        self._run_in_thread(do)

    def _on_test_circle(self) -> None:
        if not self._ensure_connected("run circle test"):
            return

        def do():
            def on_move(dx, dy, ok, err=0):
                self.root.after(0, lambda d=dx, e=dy, o=ok, r=err: self._update_feedback(d, e, o, r))
            test_circle(self.client, radius=30, steps=24, delay_ms=25, on_move=on_move)

        self._run_in_thread(do)

    def _on_custom_move(self) -> None:
        if not self._ensure_connected("run custom move"):
            return
        try:
            x = int(self.entry_x.get())
            y = int(self.entry_y.get())
        except ValueError:
            messagebox.showerror("Invalid Input", "X and Y must be integers.")
            return
        ok = move(self.client, x, y)
        err = self.client.get_last_error() if not ok else 0
        self._update_feedback(x, y, ok, err)
        if self.connected:
            self._refresh_driver_status()

    def run(self) -> None:
        self.root.protocol("WM_DELETE_WINDOW", self._on_close)
        self.root.mainloop()
        self.client.close()

    def _on_close(self) -> None:
        self._ui_alive = False
        self._stream_stop_event.set()
        if self._stream_thread and self._stream_thread.is_alive():
            self._stream_thread.join(timeout=0.5)
        self.root.destroy()


def main() -> None:
    try:
        app = InputHogApp()
        app.run()
    except Exception:
        tb = traceback.format_exc()
        _log(f"Startup error:\n{tb}")
        raise


if __name__ == "__main__":
    main()
