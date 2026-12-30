"""Que funciones de Voxforma estan instaladas y que archivos usa cada una. Lo usan el instalador, el servidor y los motores.
En piezas.json, «para» dice que funciones necesitan cada archivo: solo se borra cuando ya no lo usa ninguna."""
import json, os, re, shutil, subprocess
from pathlib import Path

FUNCIONES = ("inventar", "clonar", "convertir", "separar", "entrenar")
CLAVE = {"inventar": "modelos/voz/VoiceDesign/model.safetensors", "clonar": "modelos/voz/Base/model.safetensors",       # sin este archivo, no funciona
         "convertir": "modelos/conversion/rvc/models/embedders/contentvec/pytorch_model.bin", "separar": "modelos/separar/models/MDX_Net_Models/UVR-MDX-NET-Inst_HQ_3.onnx",
         "entrenar": "modelos/conversion/rvc/models/pretraineds/hifi-gan/f0G40k.pth"}
CARPETA = {"inventar": "modelos/voz/VoiceDesign", "clonar": "modelos/voz/Base"}       # se borran enteras
PIEZAS = json.loads(Path(__file__).with_name("piezas.json").read_text(encoding="utf-8"))
MODELOS = [p for p in PIEZAS if p["grupo"] != "librerias"]
NVIDIA = ("nvidia-smi", r"C:\Windows\System32\nvidia-smi.exe")


def quitadas(base):
    try:
        return {f for f in json.loads((Path(base) / "funciones.json").read_text(encoding="utf-8"))["quitadas"] if f in FUNCIONES}
    except (OSError, ValueError, KeyError, TypeError):
        return set()


def pendiente(base):
    """La funcion que se empezo a anadir desde Ajustes y todavia no termino de descargarse, o None."""
    try:
        f = json.loads((Path(base) / "funciones.json").read_text(encoding="utf-8")).get("pendiente")
        return f if f in FUNCIONES else None
    except (OSError, ValueError, AttributeError):
        return None


def guardar_quitadas(base, lista, pendiente=None):
    r = Path(base) / "funciones.json"
    q = r.with_suffix(".tmp")
    q.write_text(json.dumps({"quitadas": sorted(lista), **({"pendiente": pendiente} if pendiente else {})}), encoding="utf-8")
    os.replace(q, r)


def instaladas(base):
    fuera = quitadas(base)
    return [f for f in FUNCIONES if f not in fuera and (Path(base) / CLAVE[f]).is_file()]


def sobran(base, quedan):
    """Archivos de modelos que no usa ninguna de las funciones que quedan."""
    quedan, base = set(quedan), Path(base)
    return [r for r in (base / p["destino"] for p in MODELOS if not quedan & set(p["para"])) if r.is_file()]


def ocupan(rutas):
    """Lo que se libera de verdad: un archivo compartido por dos carpetas no cuenta mientras quede en la otra."""
    return sum(s.st_size for s in (os.stat(r) for r in rutas) if s.st_nlink < 2)


def libera(base, funcion):
    hay = instaladas(base)
    antes = set(sobran(base, hay))
    return ocupan(r for r in sobran(base, [f for f in hay if f != funcion]) if r not in antes)


def descarga_de(base, funcion):
    """Lo que habria que bajar para anadirla: ni lo que ya esta ni lo que esta igual en otra carpeta."""
    base, tengo = Path(base), {p["sha256"] for p in MODELOS if (Path(base) / p["destino"]).is_file()}
    return sum(p["bytes"] for p in MODELOS if funcion in p["para"] and not p.get("a_pedido") and p["sha256"] not in tengo)


def borrar_sobrantes(base, quedan):
    """Borra lo que ya no usa nadie. Devuelve lo que Windows no dejo borrar."""
    mal = []
    for f, c in CARPETA.items():
        if f not in quedan:
            shutil.rmtree(Path(base) / c, ignore_errors=True)
    for p in MODELOS:
        if not set(quedan) & set(p["para"]):       # descargas que quedaron a medias
            try:
                (Path(base) / (p["destino"] + ".parcial")).unlink(missing_ok=True)
            except OSError:
                pass
    for r in sobran(base, quedan):
        try:
            r.unlink()
        except OSError:
            mal.append(r)
    return mal


def preguntar_tarjeta(campos):
    """Lo que dice nvidia-smi de la primera tarjeta, o None."""
    for n in NVIDIA:
        try:
            r = subprocess.run([n, f"--query-gpu={campos}", "--format=csv,noheader,nounits"], capture_output=True, text=True, timeout=15, stdin=subprocess.DEVNULL,
                               **({"creationflags": 0x08000000} if os.name == "nt" else {}))
            if r.returncode == 0 and r.stdout.strip():
                return [x.strip() for x in r.stdout.strip().splitlines()[0].split(",")]
        except (OSError, ValueError, subprocess.SubprocessError):
            pass


def tarjeta_antigua(nombre=None):
    """Anterior a las GTX 16 y RTX 20 (Turing, 7.5): la version de PyTorch que usa Voxforma ya no las admite."""
    r = preguntar_tarjeta("compute_cap")
    if r and re.fullmatch(r"\d+\.\d+", r[0]):
        return float(r[0]) < 7.5
    nombre = nombre or (preguntar_tarjeta("name") or [""])[0]      # controladores que todavia no dicen compute_cap
    return bool(re.search(r"GTX (TITAN|[4-9]\d\d\b|[4-9]\d\dM|10\d\d)|\bGT ?\d{3,4}\b|\b[89]\d\dMX?\b|TITAN (X|V|Z|Black)|\bMX ?(1\d\d|2\d\d|3[0-4]\d)\b|Quadro (K|M|P|GP|GV)\d|Tesla (K|M|P|V)\d", nombre, re.I))
