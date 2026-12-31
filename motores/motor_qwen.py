"""Motor de voz de Qwen3-TTS. Recibe la carpeta de los modelos."""
import gc, os, re, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from comun import atender, responder

MODELOS = {"inventar": "VoiceDesign", "clonar": "Base"}
RAIZ = sys.argv[1]
actual = {"modo": None, "modelo": None}
LARGO_FRAGMENTO = 260   # caracteres por fragmento
LARGO_DIRECTO = 600     # hasta aqui una voz inventada se genera de una sola vez
LOTE = 4


def liberar():
    actual.update(modo=None, modelo=None)
    gc.collect()
    if "torch" in sys.modules:
        import torch
        if torch.cuda.is_available():
            torch.cuda.empty_cache()


def modelo(modo):
    if actual["modo"] != modo:
        responder(tipo="etapa", texto="Cargando el modelo de voz")
        liberar()
        import torch
        from qwen_tts import Qwen3TTSModel
        gpu = torch.cuda.is_available()
        actual["modelo"] = Qwen3TTSModel.from_pretrained(
            os.path.join(RAIZ, MODELOS[modo]), device_map="cuda:0" if gpu else "cpu",
            dtype=torch.bfloat16 if gpu else torch.float32, attn_implementation="sdpa")
        actual["modo"] = modo
    return actual["modelo"]


def fragmentar(texto, largo=LARGO_FRAGMENTO):
    """Divide en trozos que terminan en frase. Devuelve [(trozo, pausa_despues_en_segundos)]."""
    salida = []
    for parrafo in filter(None, (p.strip() for p in re.split(r"\n+", texto))):
        frases = []
        for f in re.split(r"(?<=[.!?…])\s+|(?<=[。！？])", parrafo):
            f = f.strip()
            while len(f) > largo:
                corte = max(f.rfind(c, 40, largo) for c in (", ", "; ", ": ", "，", "、"))
                if corte < 0:
                    corte = f.rfind(" ", 40, largo)
                if corte < 0:
                    corte = largo - 1
                frases.append(f[:corte + 1].strip())
                f = f[corte + 1:].strip()
            if f:
                frases.append(f)
        trozos = []
        for f in frases:
            if trozos and len(trozos[-1]) + len(f) < largo:
                trozos[-1] += " " + f
            else:
                trozos.append(f)
        salida += [(t, 0.25) for t in trozos[:-1]] + [(t, 0.55) for t in trozos[-1:]]
    return salida


def tope(texto, idioma):
    """Limite de duracion, para cortar si el modelo se queda divagando (12,5 pasos por segundo)."""
    return min(8192, int(len(texto) * (9 if idioma in ("Chinese", "Japanese", "Korean") else 3.5)) + 180)


def a_onda(x):
    import numpy as np
    return np.asarray(x, dtype=np.float32).reshape(-1)


def clonar_trozos(trozos, idioma, ref_audio, ref_texto, hechos=0, total=None):
    m = modelo("clonar")
    total = total or len(trozos)
    items = m.create_voice_clone_prompt(ref_audio=ref_audio, ref_text=ref_texto or None, x_vector_only_mode=not ref_texto)
    ondas, sr = [], 24000
    for i in range(0, len(trozos), LOTE):
        grupo = [t for t, _ in trozos[i:i + LOTE]]
        responder(tipo="etapa", texto="Generando la voz", hecho=hechos + i, total=total)
        w, sr = m.generate_voice_clone(text=grupo, language=[idioma] * len(grupo), voice_clone_prompt=items * len(grupo),
                                       max_new_tokens=max(tope(t, idioma) for t in grupo))
        ondas += [a_onda(x) for x in w]
        import torch
        torch.cuda.empty_cache() if torch.cuda.is_available() else None
    return ondas, sr


def unir(ondas, trozos, sr, salida):
    import numpy as np, soundfile as sf
    partes = []
    for k, onda in enumerate(ondas):
        partes.append(onda)
        if k + 1 < len(ondas):
            partes.append(np.zeros(int(sr * trozos[k][1]), dtype=np.float32))
    sf.write(salida, np.concatenate(partes), sr)


def inventar(texto, descripcion, idioma, salida, ref_salida):
    import soundfile as sf
    trozos = fragmentar(texto)
    directo = len(texto) <= LARGO_DIRECTO
    primero = " ".join(t for t, _ in trozos) if directo else trozos[0][0]
    m = modelo("inventar")
    responder(tipo="etapa", texto="Generando la voz", hecho=0, total=1 if directo else len(trozos))
    w, sr = m.generate_voice_design(text=primero, language=idioma, instruct=descripcion, max_new_tokens=tope(primero, idioma))
    onda = a_onda(w[0])
    sf.write(ref_salida, onda, sr)
    if directo:
        sf.write(salida, onda, sr)
    else:
        # Cada llamada inventaria una voz distinta: el resto se clona del primer trozo para que sea siempre la misma.
        resto, sr = clonar_trozos(trozos[1:], idioma, ref_salida, primero, 1, len(trozos))
        unir([onda] + resto, trozos, sr, salida)
    return {"ref_texto": primero}


def clonar(texto, idioma, ref_audio, ref_texto, salida):
    trozos = fragmentar(texto)
    ondas, sr = clonar_trozos(trozos, idioma, ref_audio, ref_texto)
    unir(ondas, trozos, sr, salida)


def escuchar(audio, red):
    """Lo que se dice en un audio corto. El modelo que escucha se suelta al acabar; el de voz, si estaba, se queda."""
    import oido
    responder(tipo="etapa", texto="Escuchando lo que dice")
    r = oido.cargar(red)
    try:
        return {"texto": oido.escuchar(r, audio)}
    finally:
        del r
        gc.collect()
        import torch
        torch.cuda.empty_cache() if torch.cuda.is_available() else None


if __name__ == "__main__":
    atender({"inventar": inventar, "clonar": clonar, "escuchar": escuchar, "liberar": liberar})
