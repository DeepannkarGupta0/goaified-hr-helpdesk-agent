"""Voice I/O helpers: Windows SAPI speech synthesis + speech recognition (best-effort).

- speak(text): uses Windows built-in speech synthesis (PowerShell System.Speech).
- listen(): uses Windows System.Speech dictation recognizer; if not available
  (no mic / non-Windows), returns "" and the CLI falls back to typing.
"""
from __future__ import annotations

import platform
import subprocess
import sys


def speak(text: str) -> bool:
    """Speak text aloud on Windows. Prints on other systems/failure."""
    text = (text or "").strip()
    if not text:
        return False
    if platform.system().lower() != "windows":
        print("[voice]", text)
        return False
    ps = (
        "Add-Type -AssemblyName System.Speech; "
        "$s = New-Object System.Speech.Synthesis.SpeechSynthesizer; "
        "$t = [Console]::In.ReadToEnd(); $s.Speak($t)"
    )
    try:
        subprocess.run(
            ["powershell", "-NoProfile", "-Command", ps],
            input=text, text=True, encoding="utf-8", errors="replace",
            timeout=40, capture_output=True,
        )
        return True
    except Exception as exc:  # noqa: BLE001
        print(f"[voice] TTS unavailable ({exc}); text answer above.", file=sys.stderr)
        return False


def listen(timeout_seconds: int = 10) -> str:
    """Listen once on the default microphone using Windows System.Speech."""
    if platform.system().lower() != "windows":
        return ""
    ps = (
        "Add-Type -AssemblyName System.Speech; "
        "$rec = New-Object System.Speech.Recognition.SpeechRecognitionEngine; "
        "$rec.SetInputToDefaultAudioDevice(); "
        "$rec.LoadGrammar((New-Object System.Speech.Recognition.DictationGrammar)); "
        "$r = $rec.Recognize([TimeSpan]::FromSeconds(" + str(int(timeout_seconds)) + ")); "
        "if ($r -ne $null) { Write-Output $r.Text }"
    )
    try:
        res = subprocess.run(
            ["powershell", "-NoProfile", "-Command", ps],
            text=True, encoding="utf-8", errors="replace",
            timeout=timeout_seconds + 8, capture_output=True,
        )
        return (res.stdout or "").strip()
    except Exception:  # noqa: BLE001
        return ""
