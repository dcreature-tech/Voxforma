"""Motor de conversion de Applio (RVC). Recibe la carpeta que contiene rvc."""
import contextlib, gc, io, os, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from comun import Aviso, atender, responder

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
    """Usa el extractor con que se entreno la voz, si esta descargado; si no, el normal de Applio."""
    nombre = (vc.cpt or {}).get("embedder_model") or "contentvec"
    carpeta = os.path.join("rvc", "models", "embedders", nombre.replace("-hubert-base", "_hubert_base"))
    return nombre if os.path.isfile(os.path.join(carpeta, "pytorch_model.bin")) else "contentvec"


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
