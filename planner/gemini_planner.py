"""
OmniAgent Gemini 3 planner.

Converts natural language (or multimodal context) into a structured JSON task plan.
Gemini is used only for planning and reasoning; execution is done by the safe executor.
"""

import json
import os
from typing import Optional, List, Any
from schema.task_schema import TaskPlan, validate_plan_structure

# API key (env GEMINI_API_KEY overrides this)
GEMINI_API_KEY_DEFAULT = "AIzaSyB1W74TSogMrqfroE-wh0oTFEYC8CoNqD4"

try:
    import google.generativeai as genai
except ImportError:
    genai = None


# All whitelisted actions for the prompt so Gemini only outputs valid actions
ACTION_SPEC = """
FILE: LIST_FILES(directory), MOVE_FILE(source, destination), COPY_FILE(source, destination),
      RENAME_FILE(path, new_name), DELETE_FILE(path), CREATE_DIRECTORY(path)
APPS: RUN_SCRIPT(script_path), OPEN_APP(app_name_or_path)
WEB:  OPEN_URL(url), DOWNLOAD_FILE(url, destination), UPLOAD_FILE(file_path, url)
AI:   GENERATE_SUMMARY(text_or_file), GENERATE_TEXT(prompt), TRANSLATE_TEXT(text, target_language), ANALYZE_DATA(data_or_file)
EMAIL: SEND_EMAIL(to, subject, body)
"""

SYSTEM_PROMPT = """You are OmniAgent's task planner. Convert the user's request into a structured JSON task plan.

RULES:
1. Output ONLY valid JSON. No prose, no markdown, no explanations.
2. Use ONLY these whitelisted actions (with exact names and args):
""" + ACTION_SPEC + """
3. Each task: {"action": "ACTION_NAME", "args": {...}} with action-specific args.
4. Break complex requests into ordered steps. Use relative paths when possible (e.g. "Downloads", "documents/file.txt").

ARGUMENT NAMES BY ACTION:
- LIST_FILES: directory
- MOVE_FILE: source, destination
- COPY_FILE: source, destination
- RENAME_FILE: path, new_name
- DELETE_FILE: path
- CREATE_DIRECTORY: path
- RUN_SCRIPT: script_path
- OPEN_APP: app_name (e.g. "notepad", "chrome", "Calculator")
- OPEN_URL: url (https only)
- DOWNLOAD_FILE: url, destination
- UPLOAD_FILE: file_path, url
- GENERATE_SUMMARY: content (text or path to file)
- GENERATE_TEXT: prompt
- TRANSLATE_TEXT: text, target_language
- ANALYZE_DATA: content (text or path)
- SEND_EMAIL: to, subject, body

OUTPUT FORMAT (JSON only):
{"tasks": [{"action": "ACTION", "args": {"key": "value"}}, ...]}

Example for "List files in Downloads then create a folder called PDFs":
{"tasks": [{"action": "LIST_FILES", "args": {"directory": "Downloads"}}, {"action": "CREATE_DIRECTORY", "args": {"path": "Downloads/PDFs"}}]}
"""


class GeminiPlanner:
    """Planner that uses Gemini 3 for reasoning and plan generation only."""

    def __init__(self, api_key: Optional[str] = None, model_name: str = "gemini-3-flash-preview"):
        if genai is None:
            raise ImportError("Install: pip install google-generativeai")
        self.api_key = api_key or os.getenv("GEMINI_API_KEY") or GEMINI_API_KEY_DEFAULT
        if not self.api_key:
            raise ValueError("Gemini API key required. Set GEMINI_API_KEY or pass api_key.")
        genai.configure(api_key=self.api_key)
        self.model = genai.GenerativeModel(model_name)

    def plan(self, user_request: str, image_parts: Optional[List[Any]] = None) -> TaskPlan:
        """
        Produce a task plan from user input. Optionally include image (e.g. screenshot) for multimodal.
        image_parts: list of dicts with "mime_type" and "data" (bytes or base64 str).
        """
        import base64
        full_prompt = f"{SYSTEM_PROMPT}\n\nUser request: {user_request}\n\nOutput JSON:"
        content_parts = [full_prompt]
        if image_parts:
            for part in image_parts:
                if isinstance(part, dict) and "data" in part and "mime_type" in part:
                    data = part["data"]
                    if isinstance(data, str):
                        data = base64.b64decode(data)
                    content_parts.append({"inline_data": {"mime_type": part["mime_type"], "data": data}})
                elif hasattr(part, "read"):  # file-like
                    content_parts.append(part)
            content = content_parts
        else:
            content = full_prompt

        try:
            response = self.model.generate_content(
                content,
                generation_config={
                    "temperature": 0.1,
                    "response_mime_type": "application/json",
                },
            )
            response_text = response.text.strip()
            if response_text.startswith("```"):
                lines = response_text.split("\n")
                response_text = "\n".join(lines[1:-1]) if len(lines) > 2 else response_text
            plan_data = json.loads(response_text)
            if not validate_plan_structure(plan_data):
                raise ValueError("Plan structure invalid")
            return TaskPlan.from_dict(plan_data)
        except json.JSONDecodeError as e:
            raise ValueError(f"Invalid JSON from planner: {e}\n{response_text[:500]}")
        except Exception as e:
            if isinstance(e, ValueError):
                raise
            err_str = str(e)
            if "API_KEY_INVALID" in err_str or "API key not valid" in err_str:
                raise ValueError(
                    "Gemini API key is invalid or expired. Get a new key at "
                    "https://aistudio.google.com/apikey then set: $env:GEMINI_API_KEY=\"your-key\""
                ) from e
            raise ValueError(f"Planner API error: {e}") from e
