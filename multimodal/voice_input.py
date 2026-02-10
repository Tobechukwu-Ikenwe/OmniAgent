"""
OmniAgent voice input module.

Captures speech from the microphone and returns text (speech-to-text).
Optional dependency: SpeechRecognition + PyAudio for local mic.
"""

from typing import Optional

try:
    import speech_recognition as sr
except ImportError:
    sr = None


def get_voice_input(language: str = "en-US") -> Optional[str]:
    """
    Listen to the microphone and return transcribed text.
    Returns None if no speech detected or if dependencies missing.
    """
    if sr is None:
        print("Voice input requires: pip install SpeechRecognition pyaudio")
        return None
    r = sr.Recognizer()
    with sr.Microphone() as source:
        print("Listening... (speak now)")
        try:
            r.adjust_for_ambient_noise(source, duration=0.5)
            audio = r.record(source, duration=5)  # 5 seconds max
        except Exception as e:
            print(f"Microphone error: {e}")
            return None
    try:
        text = r.recognize_google(audio, language=language)
        return text.strip() if text else None
    except sr.UnknownValueError:
        return None
    except sr.RequestError as e:
        print(f"Speech recognition service error: {e}")
        return None


def is_available() -> bool:
    """Return True if voice input dependencies are installed."""
    return sr is not None
