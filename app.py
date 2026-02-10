#!/usr/bin/env python3
"""
OmniAgent - Cross-platform GUI app.
Runs on Windows, macOS, and Linux. Uses tkinter (included with Python).
"""

import sys
import threading
import tkinter as tk
from tkinter import ttk, scrolledtext, messagebox, filedialog
from pathlib import Path

# Project root for imports
ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT))

from planner.gemini_planner import GeminiPlanner
from executor.task_executor import TaskExecutor
from safety.validator import TaskValidator
from schema.task_schema import TaskPlan


def run_omniagent(request: str, root_dir: Path, log_callback, ask_confirm_callback=None, image_parts=None):
    """Run plan -> validate -> (optional confirm) -> execute. log_callback(text) from any thread."""
    try:
        planner = GeminiPlanner()
        validator = TaskValidator(workspace_root=str(root_dir))
        executor = TaskExecutor(log_dir=str(root_dir / "logs"), workspace_root=str(root_dir))
    except Exception as e:
        log_callback(f"[ERROR] Init: {e}\n")
        return

    log_callback("[PLAN] Asking Gemini...\n")
    if image_parts:
        log_callback("(Using attached screenshot for context)\n")
    try:
        plan = planner.plan(request, image_parts=image_parts)
        log_callback(f"[OK] Plan has {len(plan.tasks)} task(s)\n")
        for i, t in enumerate(plan.tasks, 1):
            log_callback(f"  {i}. {t.action} {t.args}\n")
    except Exception as e:
        log_callback(f"[ERROR] Planning: {e}\n")
        return

    log_callback("\n[VALIDATE] Checking safety...\n")
    valid, errors = validator.validate_plan(plan)
    if not valid:
        log_callback("[ERROR] Validation failed:\n")
        for err in errors:
            log_callback(f"  - {err}\n")
        return
    log_callback("[OK] Plan validated.\n")

    if ask_confirm_callback and not ask_confirm_callback(len(plan.tasks)):
        log_callback("\n[CANCELLED] Execute skipped by user.\n")
        return

    log_callback("\n[EXECUTE] Running tasks...\n")
    success, results = executor.execute_plan(plan)
    for r in results:
        log_callback(f"  {r}\n")
    if success:
        log_callback("\n[OK] All tasks completed. See logs/ for audit.\n")
    else:
        log_callback("\n[ERROR] Some tasks failed. Check logs/executor.log\n")


class OmniAgentApp:
    def __init__(self):
        self.root = tk.Tk()
        self.root.title("OmniAgent")
        self.root.minsize(520, 420)
        self.root.geometry("620x500")

        # Main frame
        main = ttk.Frame(self.root, padding=10)
        main.pack(fill=tk.BOTH, expand=True)

        ttk.Label(main, text="What should I do?", font=("", 11)).pack(anchor=tk.W)

        self.input_text = tk.Text(main, height=3, wrap=tk.WORD, font=("Segoe UI", 10))
        self.input_text.pack(fill=tk.X, pady=(0, 4))
        self.input_text.insert("1.0", "List files in the current directory")
        self.input_text.focus_set()

        # Voice + Screenshot row
        voice_screen_frame = ttk.Frame(main)
        voice_screen_frame.pack(fill=tk.X, pady=(0, 4))
        self.voice_btn = ttk.Button(voice_screen_frame, text="Voice typing", command=self.on_voice)
        self.voice_btn.pack(side=tk.LEFT, padx=(0, 8))
        self.screenshot_btn = ttk.Button(voice_screen_frame, text="Attach screenshot", command=self.on_screenshot)
        self.screenshot_btn.pack(side=tk.LEFT, padx=(0, 8))
        self.screenshot_label = ttk.Label(voice_screen_frame, text="", foreground="green")
        self.screenshot_label.pack(side=tk.LEFT)
        self.screenshot_parts = []  # list of image parts for planner

        btn_frame = ttk.Frame(main)
        btn_frame.pack(fill=tk.X, pady=(0, 8))
        self.run_btn = ttk.Button(btn_frame, text="Run", command=self.on_run)
        self.run_btn.pack(side=tk.LEFT, padx=(0, 8))
        ttk.Button(btn_frame, text="Clear output", command=self.on_clear).pack(side=tk.LEFT)

        # Notebook: Output tab + Logs tab
        self.notebook = ttk.Notebook(main)
        self.notebook.pack(fill=tk.BOTH, expand=True, pady=(8, 0))

        # Tab 1: Run output
        out_frame = ttk.Frame(self.notebook, padding=0)
        self.notebook.add(out_frame, text="Output")
        ttk.Label(out_frame, text="Plan and execution results", font=("", 9)).pack(anchor=tk.W)
        self.output = scrolledtext.ScrolledText(
            out_frame, height=12, wrap=tk.WORD, font=("Consolas", 9), state=tk.DISABLED
        )
        self.output.pack(fill=tk.BOTH, expand=True, pady=(2, 0))

        # Tab 2: Log file viewer
        log_frame = ttk.Frame(self.notebook, padding=0)
        self.notebook.add(log_frame, text="Logs")
        log_header = ttk.Frame(log_frame)
        log_header.pack(fill=tk.X)
        ttk.Label(log_header, text="logs/executor.log", font=("", 9)).pack(side=tk.LEFT)
        ttk.Button(log_header, text="Refresh", command=self.refresh_logs).pack(side=tk.RIGHT)
        self.log_text = scrolledtext.ScrolledText(
            log_frame, height=12, wrap=tk.WORD, font=("Consolas", 9), state=tk.DISABLED
        )
        self.log_text.pack(fill=tk.BOTH, expand=True, pady=(4, 0))
        self.log_file = ROOT / "logs" / "executor.log"
        self.refresh_logs()

        self.root.protocol("WM_DELETE_WINDOW", self.on_close)
        self._running = False
        self._voice_busy = False

    def _show_mic_window(self):
        """Show a small window with a drawn microphone and 'Listening...'."""
        win = tk.Toplevel(self.root)
        win.title("Voice")
        win.resizable(False, False)
        win.transient(self.root)
        win.grab_set()
        f = ttk.Frame(win, padding=20)
        f.pack()
        # Draw mic on canvas: circle (head) + rectangle (handle)
        canvas = tk.Canvas(f, width=80, height=100, bg="#f0f0f0", highlightthickness=0)
        canvas.pack(pady=(0, 8))
        canvas.create_oval(15, 5, 65, 55, fill="#333", outline="#111", width=2)
        canvas.create_rectangle(35, 50, 45, 95, fill="#333", outline="#111", width=2)
        canvas.create_oval(32, 92, 48, 108, fill="#333", outline="#111")
        ttk.Label(f, text="Listening... (speak now, 5 sec)", font=("", 10)).pack()
        return win

    def on_voice(self):
        """Capture voice and append to request (runs in thread). Show mic window while listening."""
        if self._voice_busy:
            messagebox.showinfo("OmniAgent", "Voice capture already in progress.")
            return
        try:
            from multimodal.voice_input import get_voice_input, is_available
            if not is_available():
                messagebox.showinfo(
                    "OmniAgent",
                    "Voice typing requires: pip install SpeechRecognition pyaudio",
                )
                return
        except ImportError:
            messagebox.showinfo("OmniAgent", "Voice module not found.")
            return
        self._voice_busy = True
        self.voice_btn.config(state=tk.DISABLED)
        self.log("Listening... (speak now, 5 sec)\n")
        mic_win = self._show_mic_window()

        def work():
            from multimodal.voice_input import get_voice_input
            text = get_voice_input()
            def done():
                try:
                    mic_win.destroy()
                except tk.TclError:
                    pass
                self._voice_busy = False
                self.voice_btn.config(state=tk.NORMAL)
                if text:
                    self.input_text.insert(tk.END, " " + text)
                    self.log(f"[OK] Voice: \"{text}\"\n")
                else:
                    self.log("[Voice] No speech detected or error.\n")
            self.root.after(0, done)
        threading.Thread(target=work, daemon=True).start()

    def on_screenshot(self):
        """Open file dialog to choose an image file and attach for next Run."""
        path = filedialog.askopenfilename(
            title="Choose an image to attach",
            filetypes=[
                ("Image files", "*.png *.jpg *.jpeg *.gif *.webp *.bmp"),
                ("PNG", "*.png"),
                ("JPEG", "*.jpg *.jpeg"),
                ("All files", "*.*"),
            ],
        )
        if not path:
            return
        path = Path(path)
        if not path.exists():
            messagebox.showerror("OmniAgent", "File not found.")
            return
        # Determine mime type and read bytes
        ext = path.suffix.lower()
        mime = {
            ".png": "image/png",
            ".jpg": "image/jpeg",
            ".jpeg": "image/jpeg",
            ".gif": "image/gif",
            ".webp": "image/webp",
            ".bmp": "image/bmp",
        }.get(ext, "image/png")
        try:
            data = path.read_bytes()
        except Exception as e:
            messagebox.showerror("OmniAgent", f"Could not read file: {e}")
            return
        self.screenshot_parts = [{"mime_type": mime, "data": data}]
        self.screenshot_label.config(text=f"Attached: {path.name}")

    def log(self, text: str):
        def _():
            self.output.config(state=tk.NORMAL)
            self.output.insert(tk.END, text)
            self.output.see(tk.END)
            self.output.config(state=tk.DISABLED)
        self.root.after(0, _)

    def on_clear(self):
        self.output.config(state=tk.NORMAL)
        self.output.delete("1.0", tk.END)
        self.output.config(state=tk.DISABLED)

    def refresh_logs(self):
        """Load and display logs/executor.log in the Logs tab."""
        self.log_text.config(state=tk.NORMAL)
        self.log_text.delete("1.0", tk.END)
        if self.log_file.exists():
            try:
                content = self.log_file.read_text(encoding="utf-8", errors="replace")
                self.log_text.insert(tk.END, content)
            except Exception as e:
                self.log_text.insert(tk.END, f"Could not read log: {e}")
        else:
            self.log_text.insert(tk.END, "(No log file yet. Run a task to create logs/executor.log)")
        self.log_text.see(tk.END)
        self.log_text.config(state=tk.DISABLED)

    def on_run(self):
        if self._running:
            return
        request = self.input_text.get("1.0", tk.END).strip()
        if not request:
            messagebox.showinfo("OmniAgent", "Enter a request first.")
            return
        self._running = True
        self.run_btn.config(state=tk.DISABLED)
        self.log("\n--- Run ---\n")

        import queue
        confirm_q = queue.Queue()
        def ask_on_main_thread(n_tasks):
            def _():
                ok = messagebox.askyesno("OmniAgent", f"Execute {n_tasks} task(s)?")
                confirm_q.put(ok)
            self.root.after(0, _)
            return confirm_q.get()
        image_parts = self.screenshot_parts
        if image_parts:
            self.screenshot_parts = []
            self.screenshot_label.config(text="")
        def work():
            try:
                run_omniagent(request, ROOT, self.log, ask_confirm_callback=ask_on_main_thread, image_parts=image_parts)
            finally:
                def done():
                    self._running = False
                    self.run_btn.config(state=tk.NORMAL)
                    self.refresh_logs()
                self.root.after(0, done)

        threading.Thread(target=work, daemon=True).start()

    def on_close(self):
        if self._running:
            if messagebox.askokcancel("OmniAgent", "A run is in progress. Close anyway?"):
                self.root.destroy()
        else:
            self.root.destroy()

    def run(self):
        self.root.mainloop()


def main():
    app = OmniAgentApp()
    app.run()


if __name__ == "__main__":
    main()
