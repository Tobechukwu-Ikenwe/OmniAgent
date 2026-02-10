"""
OmniAgent safety validator.

Enforces whitelist of actions and safe arguments before any execution.
Unsafe or unknown actions are blocked.
"""

import os
import re
from pathlib import Path
from typing import Dict, Any, List, Tuple
from schema.task_schema import ActionType, TaskPlan, Task


class ValidationError(Exception):
    """Raised when a task fails validation."""
    pass


class TaskValidator:
    """Validates task plans against whitelist and safety rules."""

    ALLOWED_ACTIONS = {
        ActionType.LIST_FILES,
        ActionType.MOVE_FILE,
        ActionType.COPY_FILE,
        ActionType.RENAME_FILE,
        ActionType.DELETE_FILE,
        ActionType.CREATE_DIRECTORY,
        ActionType.RUN_SCRIPT,
        ActionType.OPEN_APP,
        ActionType.OPEN_URL,
        ActionType.DOWNLOAD_FILE,
        ActionType.UPLOAD_FILE,
        ActionType.GENERATE_SUMMARY,
        ActionType.GENERATE_TEXT,
        ActionType.TRANSLATE_TEXT,
        ActionType.ANALYZE_DATA,
        ActionType.SEND_EMAIL,
    }

    DANGEROUS_PATTERNS = [
        "/etc/", "/usr/bin/", "/bin/", "/sbin/",
        "/System/", "/Library/",
        "C:\\Windows\\System32\\", "C:\\Windows\\SysWOW64\\",
    ]

    # Allowed URL schemes for web actions
    SAFE_URL_SCHEMES = ("https", "http")

    def __init__(self, workspace_root: str = None):
        self.workspace_root = Path(workspace_root) if workspace_root else Path.cwd()

    def validate_plan(self, plan: TaskPlan) -> Tuple[bool, List[str]]:
        errors = []
        for i, task in enumerate(plan.tasks):
            try:
                self._validate_task(task)
            except ValidationError as e:
                errors.append(f"Task {i}: {e}")
        return len(errors) == 0, errors

    def _validate_task(self, task: Task):
        if task.action not in [a.value for a in self.ALLOWED_ACTIONS]:
            raise ValidationError(
                f"Action '{task.action}' not whitelisted. "
                f"Allowed: {[a.value for a in self.ALLOWED_ACTIONS]}"
            )
        args = task.args
        if task.action == ActionType.LIST_FILES.value:
            self._require_str(args, "directory")
            self._check_path_safe(args["directory"], must_exist=False, within_workspace=True)
        elif task.action == ActionType.MOVE_FILE.value:
            self._require_str(args, "source"); self._require_str(args, "destination")
            self._check_path_safe(args["source"], must_exist=True, must_be_file=True)
            self._check_path_safe(args["destination"], must_exist=False, within_workspace=True)
        elif task.action == ActionType.COPY_FILE.value:
            self._require_str(args, "source"); self._require_str(args, "destination")
            self._check_path_safe(args["source"], must_exist=True, must_be_file=True)
            self._check_path_safe(args["destination"], must_exist=False, within_workspace=True)
        elif task.action == ActionType.RENAME_FILE.value:
            self._require_str(args, "path"); self._require_str(args, "new_name")
            self._check_path_safe(args["path"], must_exist=True, must_be_file=True)
        elif task.action == ActionType.DELETE_FILE.value:
            self._require_str(args, "path")
            self._check_path_safe(args["path"], must_exist=True, must_be_file=True)
        elif task.action == ActionType.CREATE_DIRECTORY.value:
            self._require_str(args, "path")
            self._check_path_safe(args["path"], must_exist=False, within_workspace=True)
        elif task.action == ActionType.RUN_SCRIPT.value:
            self._require_str(args, "script_path")
            self._check_path_safe(args["script_path"], must_exist=True, must_be_file=True)
        elif task.action == ActionType.OPEN_APP.value:
            self._require_str(args, "app_name")
            # Optional: block obviously dangerous app names
            if re.match(r"^(cmd|powershell|bash|sh|sudo|rm|del)\s", args["app_name"].lower()):
                raise ValidationError("OPEN_APP: dangerous app name not allowed")
        elif task.action == ActionType.OPEN_URL.value:
            self._require_str(args, "url")
            self._check_url_safe(args["url"])
        elif task.action == ActionType.DOWNLOAD_FILE.value:
            self._require_str(args, "url"); self._require_str(args, "destination")
            self._check_url_safe(args["url"])
            self._check_path_safe(args["destination"], must_exist=False, within_workspace=True)
        elif task.action == ActionType.UPLOAD_FILE.value:
            self._require_str(args, "file_path"); self._require_str(args, "url")
            self._check_path_safe(args["file_path"], must_exist=True, must_be_file=True)
            self._check_url_safe(args["url"])
        elif task.action == ActionType.GENERATE_SUMMARY.value:
            self._require_key(args, "content")
        elif task.action == ActionType.GENERATE_TEXT.value:
            self._require_str(args, "prompt")
        elif task.action == ActionType.TRANSLATE_TEXT.value:
            self._require_key(args, "text"); self._require_str(args, "target_language")
        elif task.action == ActionType.ANALYZE_DATA.value:
            self._require_key(args, "content")
        elif task.action == ActionType.SEND_EMAIL.value:
            self._require_str(args, "to"); self._require_str(args, "subject"); self._require_key(args, "body")

    def _require_str(self, args: Dict, key: str):
        if key not in args:
            raise ValidationError(f"Missing required argument: {key}")
        if not isinstance(args[key], str):
            raise ValidationError(f"'{key}' must be a string")

    def _require_key(self, args: Dict, key: str):
        if key not in args:
            raise ValidationError(f"Missing required argument: {key}")

    def _check_path_safe(
        self,
        path_str: str,
        must_exist: bool = False,
        must_be_file: bool = False,
        must_be_dir: bool = False,
        within_workspace: bool = False,
    ):
        path = self._resolve_path(path_str)
        self._check_dangerous_path(path)
        if must_exist and not path.exists():
            raise ValidationError(f"Path does not exist: {path_str}")
        if must_be_file and path.exists() and not path.is_file():
            raise ValidationError(f"Not a file: {path_str}")
        if must_be_dir and path.exists() and not path.is_dir():
            raise ValidationError(f"Not a directory: {path_str}")
        if within_workspace or must_exist:
            try:
                path.resolve().relative_to(self.workspace_root.resolve())
            except ValueError:
                raise ValidationError(f"Path must be within workspace: {path_str}")

    def _check_url_safe(self, url: str):
        if not isinstance(url, str) or not url.strip():
            raise ValidationError("URL must be a non-empty string")
        if " " in url or "\n" in url:
            raise ValidationError("URL must not contain spaces or newlines")
        lower = url.lower()
        if not any(lower.startswith(s) for s in self.SAFE_URL_SCHEMES):
            raise ValidationError("URL must use http or https")

    def _resolve_path(self, path_str: str) -> Path:
        if os.path.isabs(path_str):
            return Path(path_str)
        return self.workspace_root / path_str

    def _check_dangerous_path(self, path: Path):
        path_str = str(path.resolve())
        for pattern in self.DANGEROUS_PATTERNS:
            if pattern in path_str:
                raise ValidationError(f"Dangerous path blocked: {path_str}")
