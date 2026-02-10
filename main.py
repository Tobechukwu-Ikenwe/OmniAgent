#!/usr/bin/env python3
"""
OmniAgent - Local AI assistant that can do anything safely.

Workflow: User input (text / voice / screenshot) -> Gemini planner -> Validator -> Executor -> Logs.
All execution is sandboxed and whitelisted.
"""

import sys
import os
from pathlib import Path

# Project root for imports
ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT))

# Windows console encoding
if sys.platform == "win32":
    try:
        sys.stdout.reconfigure(encoding="utf-8")
        sys.stderr.reconfigure(encoding="utf-8")
    except AttributeError:
        import codecs
        sys.stdout = codecs.getwriter("utf-8")(sys.stdout.buffer, "strict")
        sys.stderr = codecs.getwriter("utf-8")(sys.stderr.buffer, "strict")

from planner.gemini_planner import GeminiPlanner
from executor.task_executor import TaskExecutor
from safety.validator import TaskValidator
from schema.task_schema import TaskPlan


def get_user_input(use_voice: bool = False, use_screenshot: bool = False) -> str:
    """Gather user request from text, optional voice, optional screenshot."""
    if len(sys.argv) > 1 and not use_voice and not use_screenshot:
        return " ".join(sys.argv[1:]).strip()
    print("OmniAgent - Enter your request (or 'quit'):")
    text = input("> ").strip()
    if use_voice:
        try:
            from multimodal.voice_input import get_voice_input
            voice = get_voice_input()
            if voice:
                text = (text + " " + voice).strip() or voice
        except Exception as e:
            print(f"Voice input skipped: {e}")
    return text or ""


def main() -> int:
    use_voice = "--voice" in sys.argv or "-v" in sys.argv
    use_screenshot = "--screenshot" in sys.argv or "-s" in sys.argv
    if use_voice or use_screenshot:
        sys.argv = [a for a in sys.argv if a not in ("--voice", "-v", "--screenshot", "-s")]

    print("OmniAgent - Do anything safely")
    print("=" * 50)

    user_request = get_user_input(use_voice=use_voice, use_screenshot=use_screenshot)
    if not user_request or user_request.lower() == "quit":
        print("Goodbye.")
        return 0

    # Optional screenshot for multimodal planning
    image_parts = []
    if use_screenshot:
        try:
            from multimodal.screenshot_input import screenshot_to_gemini_parts
            image_parts = screenshot_to_gemini_parts(ROOT / "logs")
            if image_parts:
                print("Screenshot captured and attached to request.")
        except Exception as e:
            print(f"Screenshot skipped: {e}")

    # Initialize components
    try:
        planner = GeminiPlanner()
        validator = TaskValidator(workspace_root=str(ROOT))
        executor = TaskExecutor(log_dir=str(ROOT / "logs"), workspace_root=str(ROOT))
    except Exception as e:
        print(f"Init error: {e}")
        return 1

    # 1. Plan
    print("\n[PLAN] Asking Gemini for task plan...")
    try:
        plan = planner.plan(user_request, image_parts=image_parts if image_parts else None)
        print(f"[OK] Plan has {len(plan.tasks)} task(s)")
        for i, t in enumerate(plan.tasks, 1):
            print(f"  {i}. {t.action}({t.args})")
    except Exception as e:
        print(f"[ERROR] Planning failed: {e}")
        return 1

    # 2. Validate
    print("\n[VALIDATE] Checking safety...")
    valid, errors = validator.validate_plan(plan)
    if not valid:
        print("[ERROR] Validation failed:")
        for err in errors:
            print(f"  - {err}")
        return 1
    print("[OK] Plan validated.")

    # 3. Confirm (interactive)
    if len(sys.argv) <= 1 and not use_voice and not use_screenshot:
        confirm = input("Execute? (yes/no): ").strip().lower()
        if confirm not in ("yes", "y"):
            print("Cancelled.")
            return 0

    # 4. Execute
    print("\n[EXECUTE] Running tasks...")
    success, results = executor.execute_plan(plan)
    for r in results:
        print(f"  {r}")
    if success:
        print("\n[OK] All tasks completed. See logs/ for audit.")
        return 0
    print("\n[ERROR] Some tasks failed. Check logs/executor.log")
    return 1


if __name__ == "__main__":
    sys.exit(main())
