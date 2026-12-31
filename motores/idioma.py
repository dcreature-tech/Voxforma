"""Que idioma usar: el elegido en Ajustes o, la primera vez, el del sistema. Si el del sistema no esta, ingles."""
import json, os
from pathlib import Path

IDIOMAS_VENTANA = ("es", "en", "pt", "fr", "de", "it", "id", "ru", "hi")
DE_WINDOWS = {0x0A: "es", 0x09: "en", 0x16: "pt", 0x0C: "fr", 0x07: "de", 0x10: "it", 0x21: "id", 0x19: "ru", 0x39: "hi"}      # vale para cualquier pais


def idioma_sistema():
    try:
        if os.name == "nt":
            import ctypes
            return DE_WINDOWS.get(ctypes.WinDLL("kernel32").GetUserDefaultUILanguage() & 0x3FF, "en")
        codigo = next((os.environ[v] for v in ("LC_ALL", "LC_MESSAGES", "LANG") if os.environ.get(v)), "").lower()
        return next((i for i in IDIOMAS_VENTANA if codigo[:2] == i), "en")
    except Exception:
        return "en"


def idioma_en_uso(base):
    try:
        i = json.loads((Path(base) / "ajustes.json").read_text(encoding="utf-8")).get("idioma")
    except (OSError, ValueError, AttributeError):
        i = None
    return i if i in IDIOMAS_VENTANA else idioma_sistema()
