"""Que idioma usar: el elegido en Ajustes o, la primera vez, el del sistema. Solo hay espanol e ingles; cualquier otro idioma ve ingles."""
import json, os
from pathlib import Path


def idioma_sistema():
    try:
        if os.name == "nt":
            import ctypes
            return "es" if ctypes.WinDLL("kernel32").GetUserDefaultUILanguage() & 0x3FF == 0x0A else "en"      # 0x0A: espanol de cualquier pais
        codigo = next((os.environ[v] for v in ("LC_ALL", "LC_MESSAGES", "LANG") if os.environ.get(v)), "")
        return "es" if codigo.lower().startswith("es") else "en"
    except Exception:
        return "en"


def idioma_en_uso(base):
    try:
        i = json.loads((Path(base) / "ajustes.json").read_text(encoding="utf-8")).get("idioma")
    except (OSError, ValueError, AttributeError):
        i = None
    return i if i in ("es", "en") else idioma_sistema()
