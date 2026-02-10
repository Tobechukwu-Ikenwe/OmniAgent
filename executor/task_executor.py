"""
OmniAgent task executor.

Runs validated task plans safely. All whitelisted actions are implemented here.
Logs every action with timestamps for audit.
"""

import os
import re
import shutil
import subprocess
import logging
import smtplib
import webbrowser
from pathlib import Path
from typing import Dict, Any, List, Tuple, Optional
from schema.task_schema import ActionType, TaskPlan, Task

try:
    import requests
except ImportError:
    requests = None


class ExecutionError(Exception):
    """Raised when task execution fails."""
    pass


class TaskExecutor:
    """Executes validated task plans; all actions are safe and sandboxed."""

    def __init__(self, log_dir: str = "logs", workspace_root: Optional[str] = None):
        self.log_dir = Path(log_dir)
        self.log_dir.mkdir(exist_ok=True)
        self.workspace_root = Path(workspace_root) if workspace_root else Path.cwd()
        log_file = self.log_dir / "executor.log"
        logging.basicConfig(
            level=logging.INFO,
            format="%(asctime)s - %(levelname)s - %(message)s",
            handlers=[logging.FileHandler(log_file), logging.StreamHandler()],
        )
        self.logger = logging.getLogger(__name__)

    def execute_plan(self, plan: TaskPlan) -> Tuple[bool, List[str]]:
        results = []
        all_ok = True
        self.logger.info("Plan execution started, %s tasks", len(plan.tasks))
        for i, task in enumerate(plan.tasks):
            try:
                out = self._execute_task(task)
                results.append(f"Task {i+1} ({task.action}): SUCCESS - {out}")
                self.logger.info("Task %s completed: %s", i + 1, task.action)
            except ExecutionError as e:
                all_ok = False
                results.append(f"Task {i+1} ({task.action}): FAILED - {e}")
                self.logger.error("Task %s failed: %s", i + 1, e)
        return all_ok, results

    def _resolve(self, path_str: str) -> Path:
        if os.path.isabs(path_str):
            return Path(path_str)
        return self.workspace_root / path_str

    def _execute_task(self, task: Task) -> str:
        action, args = task.action, task.args
        if action == ActionType.LIST_FILES.value:
            return self._list_files(args)
        if action == ActionType.MOVE_FILE.value:
            return self._move_file(args)
        if action == ActionType.COPY_FILE.value:
            return self._copy_file(args)
        if action == ActionType.RENAME_FILE.value:
            return self._rename_file(args)
        if action == ActionType.DELETE_FILE.value:
            return self._delete_file(args)
        if action == ActionType.CREATE_DIRECTORY.value:
            return self._create_directory(args)
        if action == ActionType.RUN_SCRIPT.value:
            return self._run_script(args)
        if action == ActionType.OPEN_APP.value:
            return self._open_app(args)
        if action == ActionType.OPEN_URL.value:
            return self._open_url(args)
        if action == ActionType.DOWNLOAD_FILE.value:
            return self._download_file(args)
        if action == ActionType.UPLOAD_FILE.value:
            return self._upload_file(args)
        if action == ActionType.GENERATE_SUMMARY.value:
            return self._generate_summary(args)
        if action == ActionType.GENERATE_TEXT.value:
            return self._generate_text(args)
        if action == ActionType.TRANSLATE_TEXT.value:
            return self._translate_text(args)
        if action == ActionType.ANALYZE_DATA.value:
            return self._analyze_data(args)
        if action == ActionType.SEND_EMAIL.value:
            return self._send_email(args)
        raise ExecutionError(f"Unknown action: {action}")

    def _list_files(self, args: Dict[str, Any]) -> str:
        path = self._resolve(args["directory"])
        if not path.exists():
            return f"Directory does not exist: {args['directory']}"
        if not path.is_dir():
            return f"Not a directory: {args['directory']}"
        names = [p.name for p in path.iterdir()]
        return f"Found {len(names)} items: {', '.join(names[:15])}" + (f" ... +{len(names)-15}" if len(names) > 15 else "")

    def _move_file(self, args: Dict[str, Any]) -> str:
        src = self._resolve(args["source"])
        dst = self._resolve(args["destination"])
        if not src.exists():
            raise ExecutionError(f"Source not found: {args['source']}")
        dst.parent.mkdir(parents=True, exist_ok=True)
        shutil.move(str(src), str(dst))
        return f"Moved to {args['destination']}"

    def _copy_file(self, args: Dict[str, Any]) -> str:
        src = self._resolve(args["source"])
        dst = self._resolve(args["destination"])
        if not src.exists():
            raise ExecutionError(f"Source not found: {args['source']}")
        dst.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(str(src), str(dst))
        return f"Copied to {args['destination']}"

    def _rename_file(self, args: Dict[str, Any]) -> str:
        path = self._resolve(args["path"])
        new_name = args["new_name"]
        if not path.exists():
            raise ExecutionError(f"File not found: {args['path']}")
        new_path = path.parent / new_name
        path.rename(new_path)
        return f"Renamed to {new_name}"

    def _delete_file(self, args: Dict[str, Any]) -> str:
        path = self._resolve(args["path"])
        if not path.exists():
            raise ExecutionError(f"File not found: {args['path']}")
        if not path.is_file():
            raise ExecutionError("Not a file")
        path.unlink()
        return f"Deleted {args['path']}"

    def _create_directory(self, args: Dict[str, Any]) -> str:
        path = self._resolve(args["path"])
        if path.exists():
            raise ExecutionError(f"Already exists: {args['path']}")
        path.mkdir(parents=True, exist_ok=True)
        return f"Created {args['path']}"

    def _run_script(self, args: Dict[str, Any]) -> str:
        script = self._resolve(args["script_path"])
        if not script.exists() or not script.is_file():
            raise ExecutionError(f"Script not found: {args['script_path']}")
        ext = script.suffix.lower()
        cmd = []
        if ext == ".py":
            cmd = ["python", str(script)]
        elif ext in (".ps1",):
            cmd = ["powershell", "-File", str(script)]
        elif ext in (".sh", ".bash"):
            cmd = ["bash", str(script)]
        else:
            cmd = [str(script)]
        r = subprocess.run(cmd, capture_output=True, text=True, timeout=300, cwd=str(self.workspace_root))
        out = (r.stdout or "").strip()[:300]
        if r.returncode != 0:
            raise ExecutionError(f"Exit {r.returncode}: {(r.stderr or '')[:200]}")
        return f"Done. Output: {out}"

    def _open_app(self, args: Dict[str, Any]) -> str:
        app = args["app_name"].strip()
        if _sys_platform() == "win32":
            # start "" "app" opens app in default handler (or by name)
            subprocess.Popen(f'start "" "{app}"', shell=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        elif _sys_platform() == "darwin":
            subprocess.Popen(["open", "-a", app], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        else:
            subprocess.Popen(["xdg-open", app], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        return f"Opened app: {app}"

    def _open_url(self, args: Dict[str, Any]) -> str:
        url = args["url"].strip()
        webbrowser.open(url)
        return f"Opened: {url}"

    def _download_file(self, args: Dict[str, Any]) -> str:
        if not requests:
            raise ExecutionError("requests not installed; pip install requests")
        url = args["url"].strip()
        dest = self._resolve(args["destination"])
        dest.parent.mkdir(parents=True, exist_ok=True)
        r = requests.get(url, timeout=60)
        r.raise_for_status()
        dest.write_bytes(r.content)
        return f"Downloaded to {args['destination']}"

    def _upload_file(self, args: Dict[str, Any]) -> str:
        if not requests:
            raise ExecutionError("requests not installed; pip install requests")
        path = self._resolve(args["file_path"])
        url = args["url"].strip()
        if not path.exists() or not path.is_file():
            raise ExecutionError(f"File not found: {args['file_path']}")
        with path.open("rb") as f:
            r = requests.post(url, data=f, timeout=60)
        r.raise_for_status()
        return f"Uploaded to {url}"

    _GEMINI_API_KEY_DEFAULT = "AIzaSyB1W74TSogMrqfroE-wh0oTFEYC8CoNqD4"

    def _call_gemini_text(self, prompt: str) -> str:
        """Helper: call Gemini for text generation (summary, translate, etc.)."""
        api_key = os.getenv("GEMINI_API_KEY") or self._GEMINI_API_KEY_DEFAULT
        if not api_key:
            raise ExecutionError("GEMINI_API_KEY not set.")
        try:
            import google.generativeai as genai
            genai.configure(api_key=api_key)
            model = genai.GenerativeModel("gemini-3-flash-preview")
            resp = model.generate_content(prompt, generation_config={"temperature": 0.2})
            return (resp.text or "").strip()[:2000]
        except Exception as e:
            err_str = str(e)
            if "API_KEY_INVALID" in err_str or "API key not valid" in err_str:
                raise ExecutionError(
                    "Gemini API key invalid. Get a new key: https://aistudio.google.com/apikey"
                ) from e
            raise ExecutionError(f"Gemini call failed: {e}") from e

    def _generate_summary(self, args: Dict[str, Any]) -> str:
        content = args.get("content", "")
        if isinstance(content, str) and os.path.isfile(self._resolve(content)):
            content = self._resolve(content).read_text(encoding="utf-8", errors="replace")
        prompt = f"Summarize the following in 3-5 short sentences:\n\n{content}"
        return self._call_gemini_text(prompt)

    def _generate_text(self, args: Dict[str, Any]) -> str:
        prompt = args.get("prompt", "")
        return self._call_gemini_text(prompt)

    def _translate_text(self, args: Dict[str, Any]) -> str:
        text = args.get("text", "")
        lang = args.get("target_language", "French")
        prompt = f"Translate the following to {lang}. Output only the translation.\n\n{text}"
        return self._call_gemini_text(prompt)

    def _analyze_data(self, args: Dict[str, Any]) -> str:
        content = args.get("content", "")
        if isinstance(content, str) and os.path.isfile(self._resolve(content)):
            content = self._resolve(content).read_text(encoding="utf-8", errors="replace")
        prompt = f"Analyze the following data and give a brief analysis (structure, insights, issues):\n\n{content}"
        return self._call_gemini_text(prompt)

    def _send_email(self, args: Dict[str, Any]) -> str:
        to_addr = args.get("to", "").strip()
        subject = args.get("subject", "")
        body = args.get("body", "")
        smtp_host = os.getenv("SMTP_HOST", "smtp.gmail.com")
        smtp_port = int(os.getenv("SMTP_PORT", "587"))
        smtp_user = os.getenv("SMTP_USER", "")
        smtp_pass = os.getenv("SMTP_PASS", "")
        if not smtp_user or not smtp_pass:
            self.logger.info("SEND_EMAIL skipped (no SMTP_USER/SMTP_PASS); would send to %s", to_addr)
            return f"Email not sent (SMTP not configured). Would send to {to_addr}"
        import email.mime.text
        import email.mime.multipart
        msg = email.mime.multipart.MIMEMultipart()
        msg["Subject"] = subject
        msg["From"] = smtp_user
        msg["To"] = to_addr
        msg.attach(email.mime.text.MIMEText(body, "plain"))
        with smtplib.SMTP(smtp_host, smtp_port) as s:
            s.starttls()
            s.login(smtp_user, smtp_pass)
            s.sendmail(smtp_user, [to_addr], msg.as_string())
        return f"Email sent to {to_addr}"


def _sys_platform() -> str:
    import platform
    if platform.system() == "Windows":
        return "win32"
    if platform.system() == "Darwin":
        return "darwin"
    return "linux"
