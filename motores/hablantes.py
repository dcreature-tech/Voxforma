"""Distingue quien habla en cada momento. Saca una huella de cada trozo de voz (red ResNet34 de WeSpeaker, entrenada con VoxCeleb),
junta las que se parecen y dice que tramos son de la voz principal, que es la que mas tiempo habla."""
import os
import numpy as np

SR, SEG = 16000, 1.5            # cada huella mira segundo y medio
IGUAL, IGUAL_CORTA = 0.55, 0.40  # parecido desde el que dos grupos son la misma persona; a uno que apenas habla se le pide menos
NADIE = 0.25                    # por debajo de esto, un trozo no es de ninguna voz conocida


def _filtros(n=512, m=80):
    mel = lambda f: 1127 * np.log(1 + np.asarray(f) / 700.0)
    p, f = np.linspace(mel(20), mel(SR / 2), m + 2), mel(np.arange(n // 2 + 1) * SR / n)
    b = np.minimum((f - p[:-2, None]) / (p[1:-1] - p[:-2])[:, None], (p[2:, None] - f) / (p[2:] - p[1:-1])[:, None])
    b[:, -1] = 0
    return np.maximum(0, b).astype(np.float32)


FILTROS, VENTANA = _filtros(), np.hamming(400).astype(np.float32)


def rasgos(x):
    """Bancos de filtros como los de Kaldi, que es con lo que se entreno la red. Un cuadro cada 10 ms."""
    n = 1 + (len(x) - 400) // 160
    f = np.lib.stride_tricks.sliding_window_view(x * 32768, 400)[::160][:n].astype(np.float32)
    f = f - f.mean(1, keepdims=True)
    f = np.concatenate([f[:, :1] * 0.03, f[:, 1:] - 0.97 * f[:, :-1]], 1) * VENTANA
    return np.log(np.maximum((np.abs(np.fft.rfft(f, 512)) ** 2) @ FILTROS.T, 1.19e-7)).astype(np.float32)


def normal(v):
    return v / np.maximum(np.linalg.norm(v, axis=-1, keepdims=True), 1e-9)


class Huellas:
    def __init__(self, ruta):
        import onnxruntime
        self.red = onnxruntime.InferenceSession(ruta, providers=["CPUExecutionProvider"])
        self.nombre = self.red.get_inputs()[0].name

    def __call__(self, trozos, avance):
        r = []
        for i in range(0, len(trozos), 16):
            avance(i, len(trozos))
            f = np.stack(trozos[i:i + 16])
            r.append(self.red.run(None, {self.nombre: f - f.mean(1, keepdims=True)})[0])
        return normal(np.concatenate(r))


def islas(x):
    """Tramos con sonido, en cuadros de 10 ms, partidos en cualquier pausa de 0,15 s: entre dos personas casi siempre hay una."""
    n = len(x) // 160
    db = 20 * np.log10(np.sqrt((x[:n * 160].reshape(n, 160) ** 2).mean(1)) + 1e-7)
    db = np.convolve(db, np.ones(3) / 3, "same")
    alto, bajo = np.percentile(db, 95), np.percentile(db, 5)
    r = []
    for i in np.flatnonzero(db > max(alto - 38, min(bajo + 9, alto - 18))):
        if r and i - r[-1][1] <= 15:
            r[-1][1] = i
        else:
            r.append([i, i])
    return [(a, b + 1) for a, b in r if b - a >= 25]


def trocear(x, paso):
    """Lista de (inicio, fin, rasgos): ventanas de segundo y medio que nunca saltan de una isla a otra."""
    f, w, lista = rasgos(x), int(SEG * 100), []
    for a, b in islas(x):
        b = min(b, len(f))
        if b - a < 25:
            continue
        if b - a <= w:
            lista.append((a, b, np.resize(f[a:b], (w, 80))))      # las cortas se repiten hasta llenar la ventana
        else:
            for i in [*range(a, b - w, paso), b - w]:
                lista.append((i, i + w, f[i:i + w]))
    return lista


def agrupar(h, peso):
    """Junta las huellas por persona. Devuelve las voces, de la que mas habla a la que menos."""
    from sklearn.cluster import AgglomerativeClustering
    elegidas = np.arange(len(h))
    if len(h) > 2500:
        elegidas = np.sort(np.random.default_rng(0).choice(len(h), 2500, replace=False))
    if len(elegidas) < 2:
        return h[:1]
    g = AgglomerativeClustering(None, metric="cosine", linkage="average", distance_threshold=0.62).fit_predict(h[elegidas])
    voces = [[normal(h[elegidas[g == k]].mean(0)), float(peso[elegidas[g == k]].sum())] for k in range(g.max() + 1)]
    while len(voces) > 1:       # una misma persona gritando o susurrando puede salir en varios grupos
        c, t = np.stack([v[0] for v in voces]), np.array([v[1] for v in voces])
        corta = t < max(400, 0.1 * t.max())
        s = np.triu(c @ c.T - np.where(corta[:, None] | corta, IGUAL_CORTA, IGUAL), 1)
        s[np.tril_indices(len(voces))] = -9
        i, j = np.unravel_index(s.argmax(), s.shape)
        if s[i, j] < 0:
            break
        a, b = voces[i], voces.pop(j)
        voces[i] = [normal(a[0] * a[1] + b[0] * b[1]), a[1] + b[1]]
    voces.sort(key=lambda v: -v[1])
    return np.stack([v[0] for v in voces])


def quien_habla(audios, ruta, avance=lambda i, n: None):
    """audios: ondas a 16 kHz. Devuelve los segundos que habla cada voz (primero la principal) y, por audio, la voz de cada cuadro de 10 ms:
    su numero, -1 si no habla nadie o -2 si es alguien que apenas sale (un grito, una risa, una palabra suelta)."""
    paso = 25 if sum(len(x) for x in audios) < 900 * SR else 50
    lista = [(k, *t) for k, x in enumerate(audios) if len(x) > SR for t in trocear(x, paso)]
    quien = [np.full(len(x) // 160 + 1, -1) for x in audios]
    if not lista:
        return [], quien
    h = Huellas(ruta)([t[3] for t in lista], avance)
    dura = np.array([t[2] - t[1] for t in lista])
    claras = dura >= 80
    if claras.sum() < 2:
        claras[:] = True
    voces = agrupar(h[claras], np.minimum(dura[claras], paso).astype(float))
    while True:
        s = h @ voces.T
        for k, q in enumerate(quien):           # cada cuadro promedia todas las ventanas que lo miran
            suma, veces = np.zeros((len(q), len(voces))), np.zeros(len(q))
            for (j, a, b, _), p in zip(lista, s):
                if j == k:
                    suma[a:b] += p
                    veces[a:b] += 1
            hay = veces > 0
            m = suma[hay] / veces[hay, None]
            q[hay] = np.where(m.max(1) < NADIE, -2, m.argmax(1))
        segundos = np.array([sum(int((q == v).sum()) for q in quien) / 100 for v in range(len(voces))])
        vale = segundos >= max(1.0, 0.01 * segundos.sum())
        if vale.all() or not vale.any():
            break
        voces = voces[vale]                     # las que apenas salen no cuentan como voz
    orden = np.argsort(-segundos)
    nuevo = np.empty(len(orden), int)
    nuevo[orden] = np.arange(len(orden))
    return segundos[orden].round(1).tolist(), [np.where(q >= 0, nuevo[np.maximum(q, 0)], q) for q in quien]
