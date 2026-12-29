"""Motor de separacion: usa los modelos descargados en Ultimate Vocal Remover (MDX-Net, VR y Demucs v4) y Mel-Band RoFormer."""
import gc, hashlib, json, math, os, sys
AQUI = os.path.dirname(os.path.abspath(__file__))
sys.path[:0] = [AQUI, os.path.join(os.path.dirname(AQUI), "librerias")]
from comun import Aviso, atender, responder

RAIZ = sys.argv[1]
SR = 44100
actual = {"ruta": None, "red": None}


def liberar():
    actual.update(ruta=None, red=None)
    gc.collect()
    if "torch" in sys.modules:
        import torch
        if torch.cuda.is_available():
            torch.cuda.empty_cache()


def cargar(ruta, crear):
    if actual["ruta"] != ruta:
        responder(tipo="etapa", texto="Cargando el separador")
        liberar()
        actual.update(red=crear(), ruta=ruta)
    return actual["red"]


def equipo():
    import torch
    return "cuda" if torch.cuda.is_available() else "cpu"


def avance(i, n):
    responder(tipo="etapa", texto="Separando", hecho=i, total=n)


def mdx(mezcla, ruta, d):
    import numpy as np, torch
    from onnx_torch import Red
    red = cargar(ruta, lambda: Red(ruta).eval().mover(equipo()))
    nfft, salto, df, dt = d["mdx_n_fft_scale_set"], 1024, d["mdx_dim_f_set"], 2 ** d["mdx_dim_t_set"]
    ventana = torch.hann_window(nfft, device=equipo())
    orilla, trozo = nfft // 2, salto * (dt - 1)
    util = trozo - nfft
    pico = max(float(np.abs(mezcla).max()), 1e-6)
    n = mezcla.shape[1]
    x = np.pad(mezcla / pico, ((0, 0), (orilla, util + orilla - n % util))).astype(np.float32)
    suma, peso = np.zeros_like(x), np.zeros(x.shape[1], np.float32)
    inicios = range(0, x.shape[1], int(trozo * 0.75))
    with torch.inference_mode():
        for k, i in enumerate(inicios):
            avance(k, len(inicios))
            p = x[:, i:i + trozo]
            largo = p.shape[1]
            e = torch.stft(torch.from_numpy(np.pad(p, ((0, 0), (0, trozo - largo)))).to(ventana.device), nfft, salto,
                           window=ventana, center=True, return_complex=True)
            e = torch.view_as_real(e).permute(0, 3, 1, 2).reshape(1, 4, nfft // 2 + 1, -1)[:, :, :df].clone()
            e[:, :, :3] = 0
            y = red(e)
            y = torch.nn.functional.pad(y, (0, 0, 0, nfft // 2 + 1 - df)).reshape(2, 2, nfft // 2 + 1, -1).permute(0, 2, 3, 1).contiguous()
            y = torch.istft(torch.view_as_complex(y), nfft, salto, window=ventana, center=True, length=trozo).cpu().numpy()
            v = np.hanning(largo + 2)[1:-1].astype(np.float32)
            suma[:, i:i + largo] += y[:, :largo] * v
            peso[i:i + largo] += v
    primera = (suma / np.maximum(peso, 1e-8))[:, orilla:orilla + n] * pico
    return primera, mezcla - primera * d["compensate"]


def vr(mezcla, ruta, d):
    import librosa, numpy as np, torch
    from vr import nets, nets_new, spec_utils as su

    class P:
        param = json.load(open(os.path.join(RAIZ, "lib_v5", "vr_network", "modelparams", d["vr_model_param"] + ".json")),
                          object_pairs_hook=lambda l: {int(k) if k.isdigit() else k: v for k, v in l})
    for k in ("mid_side", "mid_side_b", "mid_side_b2", "stereo_w", "stereo_n", "reverse"):
        P.param.setdefault(k, False)
    P.param.setdefault("bins", P.param.get("n_bins"))
    tam = min([31191, 33966, 56817, 123821, 123812, 129605, 218409, 537238, 537227], key=lambda t: abs(t - math.ceil(os.path.getsize(ruta) / 1024)))
    v51 = "nout" in d or tam in (56817, 218409)

    def crear():
        r = nets_new.CascadedNet(P.param["bins"] * 2, tam, nout=d.get("nout", 32), nout_lstm=d.get("nout_lstm", 128)) if v51 \
            else nets.determine_model_capacity(P.param["bins"] * 2, tam)
        r.load_state_dict(torch.load(ruta, map_location="cpu", weights_only=True))
        return r.to(equipo()).eval()
    red = cargar(ruta, crear)
    bandas = P.param["band"]
    n = mezcla.shape[1]
    minimo = max(math.ceil(b["n_fft"] * SR / b["sr"]) for b in bandas.values())
    onda, espectros = {}, {}
    for b in range(len(bandas), 0, -1):
        c = bandas[b]
        previa, sr = (np.pad(mezcla, ((0, 0), (0, max(0, minimo - n)))), SR) if b == len(bandas) else (onda[b + 1], bandas[b + 1]["sr"])
        onda[b] = previa if sr == c["sr"] else librosa.resample(previa, orig_sr=sr, target_sr=c["sr"], res_type="polyphase")
        espectros[b] = su.wave_to_spectrogram(onda[b], c["hl"], c["n_fft"], P, band=b, is_v51_model=v51)
    mag, fase = su.preprocess(su.combine_spectrograms(espectros, P, is_v51_model=v51))
    del onda, espectros
    cuadros = mag.shape[2]
    izq, der, paso = su.make_padding(cuadros, 512, red.offset)
    m = np.pad(mag, ((0, 0), (0, 0), (izq, der)))
    m /= max(float(m.max()), 1e-8)
    total = (m.shape[2] - 2 * red.offset) // paso
    mascara = []
    with torch.inference_mode():
        for i in range(0, total, 4):
            avance(i, total)
            lote = np.stack([m[:, :, k * paso:k * paso + 512] for k in range(i, min(i + 4, total))])
            mascara.append(np.concatenate(red.predict_mask(torch.from_numpy(lote).to(equipo())).cpu().numpy(), axis=2))
    mascara = np.concatenate(mascara, axis=2)[:, :, :cuadros]
    mascara = su.adjust_aggr(mascara, d["primary_stem"] == "Vocals",
                             {"value": 0.05, "split_bin": bandas[1]["crop_stop"], "aggr_correction": P.param.get("aggr_correction")})
    giro = mag * np.exp(1j * fase)

    def a_onda(e):
        y = np.nan_to_num(su.cmb_spectrogram_to_wave(e, P, is_v51_model=v51))
        if P.param["sr"] != SR:
            y = librosa.resample(y, orig_sr=P.param["sr"], target_sr=SR, res_type="polyphase")
        return np.pad(y, ((0, 0), (0, max(0, n - y.shape[1]))))[:, :n].astype(np.float32)
    return a_onda(mascara * giro), a_onda((1 - mascara) * giro)


def demucs(mezcla, ruta):
    import numpy as np, torch
    from fractions import Fraction

    def crear():
        # El archivo contiene codigo serializado: solo se abre si es el original publicado por Demucs (su nombre lleva la huella).
        huella = os.path.splitext(os.path.basename(ruta))[0].split("-")[-1]
        with open(ruta, "rb") as f:
            if len(huella) < 8 or not hashlib.sha256(f.read()).hexdigest().startswith(huella):
                raise Aviso("El modelo de Demucs está dañado o no es el original. Vuelve a descargarlo en Ultimate Vocal Remover.")
        from demucs.states import load_model
        return load_model(torch.load(ruta, map_location="cpu", weights_only=False)).to(equipo()).eval()
    red = cargar(ruta, crear)
    x = torch.from_numpy(mezcla)
    n = x.shape[1]
    media, desv = x.mean(0).mean(), x.mean(0).std() + 1e-8
    x = (x - media) / desv
    seg = int(red.samplerate * Fraction(red.segment))
    peso = torch.minimum(torch.arange(1, seg + 1), torch.arange(seg, 0, -1)).float()
    peso /= peso.max()
    salida, suma = torch.zeros(len(red.sources), 2, n), torch.zeros(n)
    inicios = range(0, n, int(seg * 0.75))
    with torch.inference_mode():
        for k, i in enumerate(inicios):
            avance(k, len(inicios))
            t = x[:, i:i + seg]
            largo = t.shape[1]
            y = red(torch.nn.functional.pad(t, (0, seg - largo))[None].to(equipo()))[0].cpu()
            salida[..., i:i + largo] += y[..., :largo] * peso[:largo]
            suma[i:i + largo] += peso[:largo]
    return dict(zip(red.sources, (salida / suma * desv + media).numpy()))


def roformer(mezcla, ruta):
    """Saca la voz principal de una pista de voces; lo que queda son los coros."""
    import numpy as np, torch
    from roformer import MelBandRoformer, TROZO

    def crear():
        r = MelBandRoformer()
        r.load_state_dict(torch.load(ruta, map_location="cpu", weights_only=True))
        return r.to(equipo()).eval()
    red = cargar(ruta, crear)
    n, orilla, paso = mezcla.shape[1], TROZO // 2, TROZO // 2
    x = np.pad(mezcla, ((0, 0), (orilla, TROZO)))
    suma, peso = np.zeros_like(x), np.zeros(x.shape[1], np.float32)
    ventana = np.hanning(TROZO + 2)[1:-1].astype(np.float32)
    inicios = range(0, x.shape[1] - TROZO + 1, paso)
    with torch.inference_mode():
        for k, i in enumerate(inicios):
            avance(k, len(inicios))
            p = x[:, i:i + TROZO]
            if np.abs(p).max() > 1e-4:          # donde nadie canta no hay nada que hacer
                suma[:, i:i + TROZO] += red(torch.from_numpy(np.ascontiguousarray(p)).to(equipo())).float().cpu().numpy() * ventana
            peso[i:i + TROZO] += ventana
    principal = (suma / np.maximum(peso, 1e-6))[:, orilla:orilla + n]
    return principal, mezcla - principal


NOMBRES = {"Vocals": "Voz", "Instrumental": "Música", "vocals": "Voz", "drums": "Batería", "bass": "Bajo", "other": "Resto",
           "guitar": "Guitarra", "piano": "Piano"}


def separar(entrada, carpeta, tarea, ruta, familia, datos):
    import numpy as np, soundfile as sf
    responder(tipo="etapa", texto="Preparando el separador")
    x, sr = sf.read(entrada, dtype="float32", always_2d=True)
    x = x.T if x.shape[1] == 2 else np.repeat(x[:, :1].T, 2, axis=0)
    if familia == "demucs":
        p = demucs(x, ruta)
        pistas = [(NOMBRES.get(k, k), p[k]) for k in sorted(p, key=lambda k: k != "vocals")]
    elif familia == "roformer":
        pistas = list(zip(("Voz principal", "Coros"), roformer(x, ruta)))
    else:
        primera, segunda = (mdx if familia == "mdx" else vr)(x, ruta, datos)
        tipo = datos["primary_stem"]
        if tarea == "voz":
            pistas = [("Voz", primera), ("Música", segunda)] if tipo == "Vocals" else [("Voz", segunda), ("Música", primera)]
        else:
            limpia, resto = (primera, segunda) if tipo.startswith("No ") else (segunda, primera)
            pistas = [("Sin eco", limpia), ("Solo eco", resto)] if tarea == "eco" else [("Sin ruido", limpia), ("Solo ruido", resto)]
    responder(tipo="etapa", texto="Guardando las pistas")
    pico = max(1.0, *(float(np.abs(y).max()) for _, y in pistas))   # misma escala en todas: al sumarlas dan la mezcla
    lista = []
    for k, (nombre, y) in enumerate(pistas):
        archivo = os.path.join(carpeta, f"pista{k}.wav")
        sf.write(archivo, (y / pico).T, SR)
        lista.append({"nombre": nombre, "ruta": archivo})
    return {"pistas": lista}


if __name__ == "__main__":
    atender({"separar": separar, "liberar": liberar})
