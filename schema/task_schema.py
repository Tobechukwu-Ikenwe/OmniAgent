"""
Task schema definitions for OmniAgent.

Defines all whitelisted action types and the JSON structure that Gemini must output.
New actions can be added here and then implemented in validator + executor.
"""

from typing import List, Dict, Any
from dataclasses import dataclass
from enum import Enum


class ActionType(str, Enum):
    """Whitelisted action types. Add new actions here for plugin-style expansion."""
    # File operations
    LIST_FILES = "LIST_FILES"
    MOVE_FILE = "MOVE_FILE"
    COPY_FILE = "COPY_FILE"
    RENAME_FILE = "RENAME_FILE"
    DELETE_FILE = "DELETE_FILE"
    CREATE_DIRECTORY = "CREATE_DIRECTORY"
    # Script & program execution
    RUN_SCRIPT = "RUN_SCRIPT"
    OPEN_APP = "OPEN_APP"
    # Web tasks
    OPEN_URL = "OPEN_URL"
    DOWNLOAD_FILE = "DOWNLOAD_FILE"
    UPLOAD_FILE = "UPLOAD_FILE"
    # AI utilities (delegate to Gemini)
    GENERATE_SUMMARY = "GENERATE_SUMMARY"
    GENERATE_TEXT = "GENERATE_TEXT"
    TRANSLATE_TEXT = "TRANSLATE_TEXT"
    ANALYZE_DATA = "ANALYZE_DATA"
    # Email
    SEND_EMAIL = "SEND_EMAIL"


@dataclass
class Task:
    """Single task in a plan."""
    action: str
    args: Dict[str, Any]

    def to_dict(self) -> Dict[str, Any]:
        return {"action": self.action, "args": self.args}


@dataclass
class TaskPlan:
    """Full task plan from the planner."""
    tasks: List[Task]

    def to_dict(self) -> Dict[str, Any]:
        return {"tasks": [t.to_dict() for t in self.tasks]}

    @classmethod
    def from_dict(cls, data: Dict[str, Any]) -> "TaskPlan":
        tasks = [
            Task(action=t["action"], args=t["args"])
            for t in data.get("tasks", [])
        ]
        return cls(tasks=tasks)


def validate_plan_structure(data: Dict[str, Any]) -> bool:
    """Validate that the JSON has the expected shape (tasks list with action + args)."""
    if not isinstance(data, dict) or "tasks" not in data:
        return False
    if not isinstance(data["tasks"], list):
        return False
    for task in data["tasks"]:
        if not isinstance(task, dict) or "action" not in task or "args" not in task:
            return False
        if not isinstance(task["action"], str) or not isinstance(task["args"], dict):
            return False
    return True
