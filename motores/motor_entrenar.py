"""Entrenador de voces RVC. Usa las redes de Applio y sus modelos base, con un entrenamiento propio en un solo proceso:
aparta unos fragmentos que nunca entrena, mide con ellos como va y guarda el mejor punto, no el ultimo."""
import gc, json, math, os, random, sys, time
AQUI = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, AQUI)
from comun import Aviso, alto, atender, responder

RAIZ = os.path.abspath(sys.argv[1])
os.chdir(RAIZ)
sys.path.insert(1, RAIZ)
MUESTRA = os.path.join(AQUI, "muestra.wav")     # voz sintetica en espanol para ir oyendo el resultado
EXT = "contentvec"
TROZO, SOLAPE = 3.0, 0.3


def liberar():
    gc.collect()
    if "torch" in sys.modules:
        import torch
        if torch.cuda.is_available():
            torch.cuda.empty_cache()


# ------------------------------------------------------------------ preparar el audio
def frases(x, sr, fuera=None):
    """Quita los silencios y lo que dicen otras personas (fuera: que cuadros de 20 ms sobran). Devuelve los tramos (inicio, fin) en muestras."""
    import numpy as np
    h = int(sr * 0.02)
    n = len(x) // h
    if n < 10:
        return []
    db = 20 * np.log10(np.sqrt((x[:n * h].reshape(n, h) ** 2).mean(1)) + 1e-7)
    fuera = np.zeros(n, bool) if fuera is None else np.resize(np.concatenate([fuera, np.zeros(n, bool)]), n)
    if (~fuera).sum() < 10:
        return []
    alto_db, bajo_db = np.percentile(db[~fuera], 95), np.percentile(db[~fuera], 5)
    corte = max(alto_db - 38, min(bajo_db + 9, alto_db - 18))
    hay = np.flatnonzero((db > corte) & ~fuera)
    ajeno = np.concatenate([[0], np.cumsum(fuera)])        # cuantos cuadros ajenos hay antes de cada uno
    tramos = []
    for i in hay:
        if tramos and i - tramos[-1][1] <= 15 and ajeno[i] == ajeno[tramos[-1][1]]:      # huecos de hasta 0,3 s son parte del habla
            tramos[-1][1] = i
        else:
            tramos.append([i, i])
    r = []
    for a, b in tramos:
        if b - a < 7:
            continue
        b += 1
        for _ in range(4):          # un poco de margen, sin entrar en lo que dijo otra persona
            a -= a > 0 and not fuera[a - 1]
            b += b < n and not fuera[b]
        r.append((a * h, b * h))
    return r


def trocear(x, sr, fuera=None):
    """Tramos con voz convertidos en trozos de 1,2 a 3 segundos; los muy cortos se juntan con el siguiente."""
    import numpy as np
    borde = np.linspace(0, 1, int(sr * 0.01), dtype=np.float32)
    piezas, actual = [], None
    for a, b in frases(x, sr, fuera):
        p = x[a:b].copy()
        p[:len(borde)] *= borde
        p[-len(borde):] *= borde[::-1]
        actual = p if actual is None else np.concatenate([actual, p])
        if len(actual) >= sr * 1.2:
            piezas.append(actual)
            actual = None
    if actual is not None:
        if piezas:
            piezas[-1] = np.concatenate([piezas[-1], actual])
        elif len(actual) >= sr * 0.8:
            piezas.append(actual)
    trozos, largo, paso = [], int(sr * TROZO), int(sr * (TROZO - SOLAPE))
    for p in piezas:
        i = 0
        while len(p) - i > largo * 1.1:
            trozos.append(p[i:i + largo])
            i += paso
        resto = p[i:]
        trozos.append(resto if len(resto) >= sr * 1.2 else p[-min(len(p), largo):])
    return piezas, trozos


def ancho_de_banda(x, sr):
    """Hasta que frecuencia llega de verdad el audio (una nota de voz de WhatsApp no pasa de 8 kHz)."""
    import librosa, numpy as np
    e = np.abs(librosa.stft(x[:sr * 120], n_fft=2048)) ** 2
    db = 10 * np.log10(np.percentile(e, 90, axis=1) + 1e-12)
    suave = np.convolve(db, np.ones(9) / 9, "same")
    return float(np.flatnonzero(suave > suave.max() - 75).max() * sr / 2048)


def nivel(x, sr):
    import numpy as np
    h = int(sr * 0.05)
    n = max(1, len(x) // h)
    r = np.sqrt((x[:n * h].reshape(n, h) ** 2).mean(1)) if len(x) >= h else np.array([0.0])
    return float(np.sqrt((r[r > r.max() * 0.1] ** 2).mean())) if r.max() > 0 else 0.0


def tramos_de(q, v):
    """Cuadros de 10 ms (inicio, fin) donde habla una voz, juntando lo que solo separa una pausa corta."""
    import numpy as np
    c = np.flatnonzero(np.diff(np.concatenate([[0], q == v, [0]])))
    tramos = []
    for a, b in zip(c[::2], c[1::2]):
        if tramos and a - tramos[-1][1] <= 60 and (q[tramos[-1][1]:a] == -1).all():
            tramos[-1][1] = b
        else:
            tramos.append([a, b])
    return tramos


def aplicar_cortes(ondas, sr, quien, cortes):
    """Los trozos que la persona quito estan en segundos del audio de cada voz: se buscan en los originales y se marcan con -3."""
    nuevos = [q.copy() for q in quien]
    for v, trozos in cortes.items():
        antes = 0                                       # por que muestra va el audio de esa voz, igual que en guardar_voces
        for x, q, nuevo in zip(ondas, quien, nuevos):
            for a, b in tramos_de(q, int(v)):
                largo = min(len(x), b * sr // 100) - a * sr // 100
                for s0, s1 in trozos:
                    i, j = max(0, s0 * sr - antes), min(largo, s1 * sr - antes)
                    if j > i:
                        nuevo[a + int(i * 100 // sr):min(b, a + math.ceil(j * 100 / sr))] = -3
                antes += largo + sr // 7
    return nuevos


def guardar_voces(ondas, sr, quien, cuantas, carpeta):
    """Un audio por persona con todo lo que dice, en orden y con sus pausas cortas, para poder escucharla entera."""
    import numpy as np, soundfile as sf
    for v in range(cuantas):
        partes = []
        for x, q in zip(ondas, quien):
            for a, b in tramos_de(q, v):
                p = x[a * sr // 100:b * sr // 100].copy()
                n = min(len(p) // 2, sr // 200)
                p[:n] *= np.linspace(0, 1, n, dtype=np.float32)
                p[len(p) - n:] *= np.linspace(1, 0, n, dtype=np.float32)
                partes += [p, np.zeros(sr // 7, np.float32)]
        y = np.concatenate(partes)
        sf.write(os.path.join(carpeta, f"voz{v}.wav"), y * min(8.0, 0.8 / max(float(np.abs(y).max()), 1e-4)), sr)


def distinguir(ondas, sr, huellas, carpeta):
    """Averigua quien habla en cada momento y guarda el audio de cada voz. Lo recuerda, para poder elegir otra al instante."""
    import numpy as np
    from math import gcd
    from scipy.signal import resample_poly
    if not huellas:                 # sin distinguir personas: todo el audio cuenta como una sola voz
        segundos, quien = [round(sum(map(len, ondas)) / sr, 1)], [np.zeros(-(-len(x) * 100 // sr), int) for x in ondas]
        if not os.path.isfile(os.path.join(carpeta, "voz0.wav")):
            guardar_voces(ondas, sr, quien, 1, carpeta)
        return segundos, quien
    memoria = os.path.join(carpeta, "quien.npz")
    enteras = False
    if os.path.isfile(memoria):
        with np.load(memoria) as d:
            segundos, quien, enteras = d["segundos"].tolist(), [d[f"q{k}"] for k in range(len(ondas))], "enteras" in d
    else:
        responder(tipo="etapa", texto="Distinguiendo las voces")
        import hablantes
        g = gcd(16000, sr)
        segundos, quien = hablantes.quien_habla([resample_poly(x, 16000 // g, sr // g).astype(np.float32) for x in ondas], huellas,
                                                lambda i, n: responder(tipo="etapa", texto="Distinguiendo las voces", hecho=i, total=n))
    if not enteras:
        guardar_voces(ondas, sr, quien, len(segundos), carpeta)
        np.savez(memoria, segundos=segundos, enteras=True, **{f"q{k}": q for k, q in enumerate(quien)})
    return segundos, quien


def personas(entrada, huellas, carpeta, silencios=False):
    """Una pista por persona. Seguida, o con silencio donde hablan los demas para que siga cuadrando con el original."""
    import numpy as np, soundfile as sf
    from math import gcd
    from scipy.signal import resample_poly
    import hablantes
    x, sr = sf.read(entrada, dtype="float32", always_2d=True)
    g = gcd(16000, sr)
    responder(tipo="etapa", texto="Distinguiendo las voces")
    segundos, quien = hablantes.quien_habla([resample_poly(x.mean(1), 16000 // g, sr // g).astype(np.float32)], huellas,
                                            lambda i, n: responder(tipo="etapa", texto="Distinguiendo las voces", hecho=i, total=n))
    q, pistas = quien[0], []
    responder(tipo="etapa", texto="Guardando las pistas")
    for v in [*range(len(segundos)), -2]:
        if v == -2 and (q == -2).sum() < 150:       # frases sueltas de gente que apenas sale
            continue
        c = np.flatnonzero(np.diff(np.concatenate([[0], q == v, [0]])))
        tramos = []
        for a, b in zip(c[::2], c[1::2]):
            for _ in range(8):                      # un poco de margen, para no comerse el principio ni el final de las palabras
                a -= a > 0 and q[a - 1] == -1
                b += b < len(q) and q[b] == -1
            if tramos and (a <= tramos[-1][1] or a - tramos[-1][1] <= 60 and (q[tramos[-1][1]:a] == -1).all()):
                tramos[-1][1] = b
            else:
                tramos.append([a, b])
        y = np.zeros_like(x) if silencios else []
        for a, b in tramos:
            a, b = a * sr // 100, min(len(x), b * sr // 100)
            p = x[a:b].copy()
            n = min(len(p) // 2, sr // 100)
            subida = np.linspace(0, 1, n, dtype=np.float32)[:, None]
            p[:n] *= subida
            p[len(p) - n:] *= subida[::-1]
            if silencios:
                y[a:b] = p
            else:
                y += [p, np.zeros((sr // 7, x.shape[1]), np.float32)]
        ruta = os.path.join(carpeta, f"persona{len(pistas)}.wav")
        sf.write(ruta, y if silencios else np.concatenate(y), sr)
        pistas.append({"nombre": "Voces sueltas" if v == -2 else f"Persona {v + 1}", "ruta": ruta})
    return {"pistas": pistas}


def ajenos(q, elegidas):
    """Cuadros de 20 ms que hay que quitar: donde habla alguien que no se eligio, con un poco de margen."""
    import numpy as np
    malo = (q != -1) & ~np.isin(q, elegidas)
    bueno = (q != -1) & ~malo
    malo = (np.convolve(malo, np.ones(17), "same") > 0) & ~bueno
    malo = malo[:len(malo) // 2 * 2].reshape(-1, 2)
    return malo.any(1)


def preparar(entradas, salida, huellas=None, carpeta=None, elegidas=None, cortes=None):
    """Junta los audios ya limpios, sin silencios y con el volumen igualado. Con huellas se queda solo con la voz que mas habla,
    o con las elegidas, y sin los trozos cortados a mano. Devuelve como quedo."""
    import numpy as np, soundfile as sf
    from scipy import signal
    responder(tipo="etapa", texto="Quitando silencios")
    partes, total, roto = [], 0.0, 0.0
    sr = 44100
    pausa = np.zeros(int(sr * 0.35), np.float32)
    ondas, voces, otras, a_mano = [], [], 0.0, 0.0
    for e in entradas:
        x, sr0 = sf.read(e, dtype="float32", always_2d=True)
        assert sr0 == sr
        ondas.append(x.mean(1))
    voces, quien = distinguir(ondas, sr, huellas, carpeta)
    elegidas = [v for v in (elegidas or [0]) if v < len(voces)] or [0]
    cortes = {int(v): c for v, c in (cortes or {}).items() if c and int(v) < len(voces)}
    todo, quien = quien, aplicar_cortes(ondas, sr, quien, cortes)
    responder(tipo="etapa", texto="Quitando silencios")
    for k, x in enumerate(ondas):
        fuera = None
        if voces:
            fuera, mias = ajenos(quien[k], elegidas), np.isin(todo[k], elegidas)
            otras += float(((todo[k] != -1) & ~mias).sum()) / 100
            a_mano += float((mias & (quien[k] == -3)).sum()) / 100
        total += len(x) / sr
        roto = max(roto, float((np.abs(x) > 0.999).mean()))
        x = signal.sosfiltfilt(signal.butter(5, 48, "high", fs=sr, output="sos"), x).astype(np.float32)
        piezas, _ = trocear(x, sr, fuera)
        if not piezas:
            continue
        g = 0.1 / max(nivel(np.concatenate(piezas), sr), 1e-5)
        for p in piezas:
            p = p * min(g, 0.95 / max(float(np.abs(p).max()), 1e-5))
            partes += [p, pausa]
    if not partes:
        raise Aviso("No encontré una voz clara en ese audio. Prueba con otra grabación.")
    limpio = np.concatenate(partes)
    limpio += np.random.default_rng(0).normal(0, 1e-4, len(limpio)).astype(np.float32)    # un silencio absoluto no es natural y confunde al modelo
    sf.write(salida, limpio, sr)
    util = sum(len(p) for p in partes[::2]) / sr
    return {"total": round(total, 1), "util": round(util, 1), "banda": round(ancho_de_banda(np.concatenate(partes[::2]), sr)), "roto": roto > 0.002,
            "voces": [{"segundos": round(max(0.0, s - sum(float(((t == v) & (q == -3)).sum()) for t, q in zip(todo, quien)) / 100), 1), "usada": v in elegidas,
                       "cortes": cortes.get(v, [])} for v, s in enumerate(voces)], "otras": round(otras, 1), "a_mano": round(a_mano, 1)}


# ------------------------------------------------------------------ entrenar
def tono_grueso(f0):
    import numpy as np
    a, b = 1127 * math.log(1 + 50 / 700), 1127 * math.log(1 + 1100 / 700)
    m = 1127 * np.log(1 + f0 / 700)
    return np.rint(np.clip((m - a) * 254 / (b - a) + 1, 1, 255)).astype("int64")


class Extractor:
    def __init__(self, equipo):
        from rvc.lib.predictors.f0 import RMVPE
        from rvc.lib.utils import load_embedding
        self.equipo = equipo
        self.hubert = load_embedding(EXT).to(equipo).float().eval()
        self.f0 = RMVPE(device=equipo)

    def __call__(self, x16):
        import numpy as np, torch
        with torch.no_grad():
            r = self.hubert(torch.from_numpy(x16).float().view(1, -1).to(self.equipo))["last_hidden_state"][0].float().cpu().numpy()
        return r, np.asarray(self.f0.get_f0(x16, filter_radius=0.03), dtype="float32")


def renombrar(pesos):
    return {k.replace(".parametrizations.weight.original1", ".weight_v").replace(".parametrizations.weight.original0", ".weight_g"): v
            for k, v in pesos.items()}


def guardar_voz(pesos, h, nombre, paso, epoca, segundos, ruta):
    import torch
    m, d = h["model"], h["data"]
    ficha = {"weight": renombrar({k: v.half() for k, v in pesos.items() if "enc_q" not in k}),
             "config": [d["filter_length"] // 2 + 1, 32, m["inter_channels"], m["hidden_channels"], m["filter_channels"], m["n_heads"], m["n_layers"],
                        m["kernel_size"], m["p_dropout"], m["resblock"], m["resblock_kernel_sizes"], m["resblock_dilation_sizes"], m["upsample_rates"],
                        m["upsample_initial_channel"], m["upsample_kernel_sizes"], m["spk_embed_dim"], m["gin_channels"], d["sample_rate"]],
             "epoch": epoca, "step": paso, "sr": d["sample_rate"], "f0": True, "version": "v2", "model_name": nombre, "author": "Voxforma",
             "embedder_model": EXT, "speakers_id": 1, "vocoder": "HiFi-GAN", "dataset_length": f"{int(segundos // 60)}:{int(segundos % 60):02}"}
    torch.save(ficha, ruta + ".parcial")
    os.replace(ruta + ".parcial", ruta)


def pasos_para(segundos, calidad):
    """Cuanto entrenar segun el audio que hay: con poco, insistir demasiado empeora la voz."""
    base = 1000 + 510 * min(segundos / 60, 14)
    return int(base * {"rapida": 0.45, "maxima": 1.7}.get(calidad, 1.0))


def no_dormir(activo):
    if os.name == "nt":
        import ctypes
        ctypes.windll.kernel32.SetThreadExecutionState(0x80000001 if activo else 0x80000000)


def entrenar(audio, carpeta, nombre, muestra, calidad="normal", banda=20000, pasos=None, lote=None):
    alto.clear()
    no_dormir(True)
    try:
        return _entrenar(audio, carpeta, nombre, muestra, calidad, banda, pasos, lote)
    finally:
        no_dormir(False)


def _entrenar(audio, carpeta, nombre, muestra, calidad, banda, pasos, lote):
    responder(tipo="etapa", texto="Cargando el entrenador")
    import faiss, librosa, numpy as np, soundfile as sf, torch
    import torch.nn.functional as F
    from rvc.lib.algorithm import commons
    from rvc.lib.algorithm.discriminators import MultiPeriodDiscriminator
    from rvc.lib.algorithm.synthesizers import Synthesizer
    from rvc.train.losses import discriminator_loss, feature_loss, generator_loss, kl_loss
    from rvc.train.mel_processing import mel_spectrogram_torch, spectrogram_torch
    gpu = torch.cuda.is_available()
    eq = torch.device("cuda" if gpu else "cpu")
    torch.manual_seed(1234); random.seed(1234); np.random.seed(1234)
    sr = 40000 if banda > 13500 else 32000
    h = json.load(open(os.path.join("rvc", "configs", f"{sr}.json")))
    d, t = h["data"], h["train"]
    salto, seg = d["hop_length"], t["segment_size"]

    # --- datos
    responder(tipo="etapa", texto="Analizando la voz")
    x, sr0 = sf.read(audio, dtype="float32")
    _, trozos = trocear(librosa.resample(x, orig_sr=sr0, target_sr=sr, res_type="soxr_vhq"), sr)
    ext = Extractor(eq)
    datos, tonos = [], []

    def ficha(y):
        p, f = ext(librosa.resample(y, orig_sr=sr, target_sr=16000, res_type="soxr_vhq").astype("float32"))
        p = np.repeat(p, 2, axis=0)
        n = min(len(p), len(f), len(y) // salto)
        s = spectrogram_torch(torch.from_numpy(y[:n * salto])[None], d["filter_length"], salto, d["win_length"])[0][:, :n]
        n = min(n, s.shape[1])
        return {"p": torch.from_numpy(p[:n].copy()), "f": torch.from_numpy(f[:n].copy()), "g": torch.from_numpy(tono_grueso(f[:n])),
                "s": s[:, :n], "y": torch.from_numpy(y[:n * salto].copy()), "n": n}
    for i, y in enumerate(trozos):
        if i % 10 == 0:
            responder(tipo="etapa", texto="Analizando la voz", hecho=i, total=len(trozos))
        # misma formula de volumen que Applio: iguala sin aplastar
        y = (y / max(float(np.abs(y).max()), 1e-4) * 0.675 + 0.25 * y).astype("float32")
        c = ficha(y)
        voz = float((c["f"] > 0).float().mean())
        if voz > 0.2 and c["n"] > seg // salto + 2:       # sin tono: ruido, respiraciones o aplausos
            datos.append(c)
            tonos.append(c["f"][c["f"] > 0])
    if len(datos) < 6:
        raise Aviso("Queda muy poca voz clara para entrenar. Hacen falta al menos 30 segundos hablando.")
    segundos = sum(c["n"] for c in datos) * salto / sr
    tono = float(torch.cat(tonos).median())
    # muestra para ir escuchando: se lleva al tono de la voz nueva
    z, szr = sf.read(MUESTRA, dtype="float32")
    prueba = ficha(librosa.resample(z, orig_sr=szr, target_sr=sr, res_type="soxr_vhq").astype("float32"))
    k = tono / float(prueba["f"][prueba["f"] > 0].median())
    prueba["f"] = prueba["f"] * k
    prueba["g"] = torch.from_numpy(tono_grueso(prueba["f"].numpy()))
    silencio = ficha(np.random.default_rng(0).normal(0, 1e-4, sr * 2).astype("float32"))
    silencio["f"] *= 0
    silencio["g"] = torch.ones_like(silencio["g"])
    del ext
    liberar()
    orden = list(range(len(datos)))
    random.shuffle(orden)
    aparte = [datos[i] for i in orden[:max(2, min(10, len(datos) // 15))]]
    ensayo = [datos[i] for i in orden[len(aparte):]]
    ensayo += [silencio] * max(1, len(ensayo) // 40)

    # --- redes
    responder(tipo="etapa", texto="Cargando la voz base")
    base = os.path.join("rvc", "models", "pretraineds", "hifi-gan")

    def cargar(x):
        return torch.load(os.path.join(base, f"f0{x}{sr // 1000}k.pth"), map_location="cpu", weights_only=True)["model"]
    pg = cargar("G")
    h["model"]["spk_embed_dim"] = pg["emb_g.weight"].shape[0]
    G = Synthesizer(d["filter_length"] // 2 + 1, seg // salto, **h["model"], use_f0=True, sr=sr, vocoder="HiFi-GAN", checkpointing=False, randomized=True)
    G.load_state_dict(pg)
    D = MultiPeriodDiscriminator(False, version="v2")
    D.load_state_dict(cargar("D"))
    del pg
    G, D = G.to(eq), D.to(eq)
    og, od = (torch.optim.AdamW(m.parameters(), t["learning_rate"], betas=t["betas"], eps=t["eps"]) for m in (G, D))
    escala = torch.amp.GradScaler("cuda", enabled=gpu)
    amp = lambda: torch.autocast("cuda", dtype=torch.float16, enabled=gpu)
    mel = lambda y: mel_spectrogram_torch(y.float().squeeze(1), d["filter_length"], d["n_mel_channels"], sr, salto, d["win_length"], d["mel_fmin"], d["mel_fmax"])
    pasos = pasos or pasos_para(segundos, calidad)
    lote = lote or (4 if segundos < 300 else 8)

    def juntar(g):
        m = max(c["n"] for c in g)
        r = lambda k, dim=0: torch.stack([F.pad(c[k], (0, m - c["n"]) if dim else (0, 0) * (c[k].dim() - 1) + (0, m - c["n"])) for c in g]).to(eq)
        return (r("p"), torch.tensor([c["n"] for c in g], device=eq), r("g"), r("f"), r("s", 1),
                torch.stack([F.pad(c["y"], (0, (m - c["n"]) * salto)) for c in g])[:, None].to(eq), torch.zeros(len(g), dtype=torch.long, device=eq))

    def grupos():
        """Vueltas al audio en orden aleatorio, juntando trozos de largo parecido."""
        while True:
            o = sorted(random.sample(range(len(ensayo)), len(ensayo)), key=lambda i: ensayo[i]["n"] + random.random() * 40)
            g = [o[i:i + lote] for i in range(0, len(o), lote)]
            if len(g[-1]) < lote:
                g[-1] += random.choices(o, k=lote - len(g[-1]))
            random.shuffle(g)
            for q in g:
                yield [ensayo[i] for i in q]

    def decir(c):
        with torch.no_grad():
            torch.manual_seed(7)
            return G.infer(c["p"][None].to(eq), torch.tensor([c["n"]], device=eq), c["g"][None].to(eq), c["f"][None].to(eq),
                           torch.zeros(1, dtype=torch.long, device=eq))[0].float()

    def examinar():
        G.eval()
        estado = torch.get_rng_state()
        # se ignora lo que esta por debajo de lo audible: si no, mandarian los silencios
        oido = lambda y: mel(y).clamp(min=-7)
        e = [float((oido(decir(c)) - oido(c["y"][None, None].to(eq))).abs().mean()) for c in aparte]
        o = decir(prueba)[0, 0].cpu().numpy()
        sf.write(muestra + ".parcial", o / max(1.0, float(np.abs(o).max()) / 0.95), sr, format="WAV")
        try:
            os.replace(muestra + ".parcial", muestra)
        except PermissionError:     # la estan escuchando: se actualizara en el siguiente examen
            pass
        torch.set_rng_state(estado)
        G.train()
        return sum(e) / len(e)

    copia = lambda: {k: v.detach().cpu().clone() for k, v in G.state_dict().items()}
    G.train(); D.train()
    cada = max(50, pasos // 16) if pasos >= 200 else max(1, pasos // 4)
    notas = [(0, examinar())]
    mejor = None
    fuente, paso, t0, ultimo = grupos(), 0, time.time(), 0.0
    vueltas = 0.0       # epocas: veces que ha pasado por todo el audio
    while paso < pasos:
        try:
            p, pl, g, f, s, y, sid = juntar(next(fuente))
            with amp():
                yh, ids, _, zm, (z_, zp, mp, lp, mq, lq) = G(p, pl, g, f, s, pl, sid)
                y = commons.slice_segments(y, ids * salto, seg, dim=3)
                dr, dg, _, _ = D(y, yh.detach())
            ld, _, _ = discriminator_loss(dr, dg)
            od.zero_grad(set_to_none=True)
            escala.scale(ld).backward()
            escala.step(od)
            with amp():
                _, dg, fr, fg = D(y, yh)
            lm = F.l1_loss(mel(y), mel(yh))
            total = generator_loss(dg)[0] + feature_loss(fr, fg) + lm * t["c_mel"] + kl_loss(zp.float(), lq.float(), mp.float(), lp.float(), zm.float()) * t["c_kl"]
            og.zero_grad(set_to_none=True)
            escala.scale(total).backward()
            escala.step(og)
            escala.update()
        except torch.OutOfMemoryError:
            if lote <= 2:
                raise
            lote = lote // 2
            p = s = y = yh = dr = dg = fr = fg = total = ld = z_ = zp = mp = lp = mq = lq = None
            og.zero_grad(set_to_none=True); od.zero_grad(set_to_none=True)
            liberar()
            print(f"Sin memoria: sigo con lotes de {lote}")
            fuente = grupos()
            continue
        paso += 1
        vueltas += lote / len(ensayo)
        if paso == 5:
            t0, p0 = time.time(), paso
        if time.time() - ultimo > 1:
            ultimo = time.time()
            responder(tipo="etapa", texto="Entrenando", hecho=paso, total=pasos, muestra=len(notas), epoca=int(vueltas) + 1, epocas=max(int(vueltas) + 1, round(vueltas + (pasos - paso) * lote / len(ensayo))),
                      quedan=round((time.time() - t0) / (paso - p0) * (pasos - paso) * 1.06) if paso > 15 else None)
        fin = alto.is_set()
        if paso % cada == 0 or paso == pasos or fin:
            nota = examinar()
            notas.append((paso, nota))
            print(f"paso {paso}/{pasos} lote {lote} mel {float(lm):.3f} examen {nota:.4f} {time.time() - t0:.0f}s", flush=True)
            if not math.isfinite(nota):
                raise RuntimeError("El entrenamiento se volvió inestable. Vuelve a intentarlo.")
            # antes del 40 % la voz aun no se parece del todo, aunque el examen ya salga bien
            if fin or paso >= pasos * 0.4 or mejor is None:
                if mejor is None or mejor[1] < pasos * 0.4 or nota <= mejor[0] * 1.003:
                    mejor = (nota, paso, copia(), max(1, round(vueltas)))
            # si lleva una cuarta parte sin mejorar, seguir solo empeoraria la voz
            if fin or (paso >= pasos * 0.65 and paso - mejor[1] >= pasos * 0.25):
                break

    # --- guardar
    responder(tipo="etapa", texto="Guardando la voz")
    os.makedirs(carpeta, exist_ok=True)
    nombre = f"{nombre}_{mejor[3]}e"        # como Applio: el nombre lleva las epocas de lo que se guarda
    G.load_state_dict(mejor[2])
    examinar()
    guardar_voz(mejor[2], h, nombre, mejor[1], mejor[3], segundos, os.path.join(carpeta, f"{nombre}.pth"))
    rasgos = np.concatenate([c["p"][::2].numpy() for c in datos]).astype("float32")
    np.random.shuffle(rasgos)
    n = max(1, min(int(16 * math.sqrt(len(rasgos))), len(rasgos) // 39))
    ind = faiss.index_factory(768, f"IVF{n},Flat")
    faiss.extract_index_ivf(ind).nprobe = 1
    ind.train(rasgos)
    ind.add(rasgos)
    faiss.write_index(ind, os.path.join(carpeta, f"{nombre}.index"))
    json.dump({"tono": round(tono, 1), "segundos": round(segundos, 1), "pasos": paso, "mejor": mejor[1], "epocas": max(1, round(vueltas)), "mejor_epoca": mejor[3], "examenes": notas, "sr": sr, "lote": lote},
              open(os.path.join(carpeta, "entrenamiento.json"), "w"))
    G = D = og = od = None
    liberar()
    return {"tono": tono, "segundos": segundos, "nombre": nombre, "paso": mejor[1], "pasos": paso, "epoca": mejor[3], "epocas": max(1, round(vueltas)), "examenes": notas}


if __name__ == "__main__":
    atender({"preparar": preparar, "personas": personas, "entrenar": entrenar, "liberar": liberar})
