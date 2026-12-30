"""Motor de conversion de Applio (RVC). Recibe la carpeta que contiene rvc."""
import contextlib, gc, hashlib, io, os, sys, urllib.request
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from comun import Aviso, atender, responder
from funciones import MODELOS

RAIZ = os.path.abspath(sys.argv[1])
os.chdir(RAIZ)               # Applio busca sus archivos desde la carpeta actual
sys.path.insert(1, RAIZ)
actual = {"vc": None}


def liberar():
    actual["vc"] = None
    gc.collect()
    if "torch" in sys.modules:
        import torch
        if torch.cuda.is_available():
            torch.cuda.empty_cache()


def preparar():
    from rvc.infer.infer import VoiceConverter  # noqa: F401  (adelanta la carga de librerias)


def extractor(vc):
    """Usa el extractor con que se entreno la voz. Casi todas llevan el normal; el japones se descarga la primera vez que hace falta."""
    nombre = (vc.cpt or {}).get("embedder_model") or "contentvec"
    ruta = os.path.join("rvc", "models", "embedders", nombre.replace("-hubert-base", "_hubert_base"), "pytorch_model.bin")
    if not os.path.isfile(ruta):
        pieza = next((p for p in MODELOS if p.get("a_pedido") and p["destino"].endswith(ruta.replace(os.sep, "/"))), None)
        if not pieza:
            return "contentvec"
        descargar(pieza, ruta)
    return nombre


def descargar(pieza, ruta):
    parcial, sha, n = ruta + ".parcial", hashlib.sha256(), 0
    os.makedirs(os.path.dirname(ruta), exist_ok=True)
    try:
        with urllib.request.urlopen(urllib.request.Request(pieza["url"][0], headers={"User-Agent": "Voxforma"}), timeout=40) as s, open(parcial, "wb") as f:
            while b := s.read(1 << 20):
                f.write(b)
                sha.update(b)
                n += len(b)
                responder(tipo="etapa", texto="Descargando un archivo que necesita esta voz (solo la primera vez)", hecho=n >> 20, total=pieza["bytes"] >> 20)
        if sha.hexdigest() != pieza["sha256"]:
            raise OSError("huella")
        os.replace(parcial, ruta)
    except OSError as e:
        print("descarga:", repr(e), file=sys.stderr)
        if os.path.isfile(parcial):
            os.unlink(parcial)
        raise Aviso("Esta voz necesita un archivo de 378 MB que no se pudo descargar. Conéctate a internet y vuelve a intentarlo.")


class Copia(io.TextIOBase):
    def __init__(self): self.texto = ""
    def write(self, s):
        self.texto += s
        sys.stderr.write(s)
        return len(s)
    def flush(self): sys.stderr.flush()


def convertir(entrada, salida, modelo, indice, ajuste="igual", semitonos=0, parecido=0.75, proteccion=0.33,
              volumen=1.0, metodo="rmvpe", limpiar=False, dividir=False, autotune=False):
    responder(tipo="etapa", texto="Preparando el cambio de voz")
    from rvc.infer.infer import VoiceConverter
    if actual["vc"] is None:
        actual["vc"] = VoiceConverter()
    vc = actual["vc"]
    vc.get_vc(modelo, 0)
    if vc.cpt is None:
        raise Aviso("No encuentro el archivo de esa voz. Actualiza la lista de voces.")
    responder(tipo="etapa", texto="Cambiando la voz")
    copia = Copia()
    with contextlib.redirect_stdout(copia):
        vc.convert_audio(
            audio_input_path=entrada, audio_output_path=salida, model_path=modelo, index_path=indice or "",
            pitch=int(semitonos), f0_method=metodo, index_rate=float(parecido), volume_envelope=float(volumen),
            protect=float(proteccion), split_audio=bool(dividir), f0_autotune=bool(autotune),
            proposed_pitch=ajuste != "igual", proposed_pitch_threshold=255.0 if ajuste == "aguda" else 155.0,
            clean_audio=bool(limpiar), clean_strength=0.5, export_format="WAV", embedder_model=extractor(vc))
    # Applio no lanza los errores, solo los imprime
    if not os.path.isfile(salida):
        lineas = [l for l in copia.texto.splitlines() if "An error occurred" in l]
        raise RuntimeError(lineas[-1].split(": ", 1)[-1] if lineas else "La conversión no devolvió ningún audio")
    gc.collect()


if __name__ == "__main__":
    atender({"convertir": convertir, "preparar": preparar, "liberar": liberar})
