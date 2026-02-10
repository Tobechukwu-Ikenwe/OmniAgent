"""Multimodal input: voice and screenshot."""
from .voice_input import get_voice_input, is_available as voice_available
from .screenshot_input import capture_screenshot, screenshot_to_gemini_parts, is_available as screenshot_available
