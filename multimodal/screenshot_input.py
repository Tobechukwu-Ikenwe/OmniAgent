"""
OmniAgent screenshot input module.

Captures a screenshot and returns image data for the planner (multimodal).
Optional dependency: mss or PIL for cross-platform capture.
"""

from typing import Optional, Any, List
from pathlib import Path

# Prefer mss (faster); fallback to PIL ImageGrab (Windows) or no capture
try:
    import mss
    import mss.tools
    _HAS_MSS = True
except ImportError:
    _HAS_MSS = False

try:
    from PIL import Image
    import io
    _HAS_PIL = True
except ImportError:
    _HAS_PIL = False


def capture_screenshot() -> Optional[Any]:
    """
    Capture the primary screen and return an image part suitable for Gemini API.
    Returns None if capture not available.
    """
    if _HAS_MSS:
        with mss.mss() as s:
            monitor = s.monitors[0]
            shot = s.grab(monitor)
            # Convert to PIL Image for consistency
            if _HAS_PIL:
                img = Image.frombytes("RGB", shot.size, shot.bgra, "raw", "BGRX")
                return img
            # Else return raw bytes + size for alternative handling
            return {"raw": shot.bgra, "size": shot.size}
    if _HAS_PIL:
        try:
            from PIL import ImageGrab
            img = ImageGrab.grab()
            return img
        except Exception:
            pass
    return None


def screenshot_to_gemini_parts(save_dir: Optional[Path] = None) -> List[Any]:
    """
    Capture screenshot and return list of parts for Gemini generate_content.
    Each part is a dict with mime_type and data (bytes).
    """
    img = capture_screenshot()
    if img is None:
        return []
    parts = []
    if _HAS_PIL and isinstance(img, Image.Image):
        buf = io.BytesIO()
        img.save(buf, format="PNG")
        data = buf.getvalue()
        parts.append({"mime_type": "image/png", "data": data})
        if save_dir:
            save_dir = Path(save_dir)
            save_dir.mkdir(parents=True, exist_ok=True)
            img.save(save_dir / "screenshot.png")
    return parts


def is_available() -> bool:
    """Return True if screenshot capture is available."""
    return _HAS_MSS or _HAS_PIL
