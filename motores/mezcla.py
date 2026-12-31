"""Pone la voz convertida en el sitio de la original dentro de la cancion. RVC devuelve voces mas apagadas y mas planas:
con el mismo volumen medio, la musica las tapa. Se iguala el brillo, se siguen las subidas de la original y se mide como oye el oido."""
import numpy as np
from scipy.ndimage import minimum_filter1d, uniform_filter1d
from scipy.signal import bilinear, fftconvolve, firwin2, lfilter, welch

SR = 44100
FRECUENCIAS = np.array([500, 700, 1000, 1400, 2000, 2800, 4000, 5600, 8000, 11000, 16000], float)
SUBE = np.array([0, 2, 4, 5, 6, 7, 7, 7, 6, 4, 0], float)        # lo maximo que se corrige en cada una: mas arriba RVC deja ruido
TECHO = 0.98


def _pesar(x):
    """Filtro K (ITU-R BS.1770): quita graves y realza agudos, como el oido."""
    g, q, f = 3.99984385397, 0.7071752369554193, 1681.9744509555319
    k, v = np.tan(np.pi * f / SR), 10 ** (g / 20)
    b_ = v ** 0.499666774155
    a0 = 1 + k / q + k * k
    x = lfilter(np.array([v + b_ * k / q + k * k, 2 * (k * k - v), v - b_ * k / q + k * k]) / a0, [1, 2 * (k * k - 1) / a0, (1 - k / q + k * k) / a0], x, axis=0)
    k, q = np.tan(np.pi * 38.13547087613982 / SR), 0.5003270373253953
    a0 = 1 + k / q + k * k
    return lfilter([1, -2, 1], [1, 2 * (k * k - 1) / a0, (1 - k / q + k * k) / a0], x, axis=0)


def _energia(x, largo, paso):
    """Energia (suma de canales) en ventanas de «largo» cada «paso» muestras."""
    c = np.concatenate([[0.0], np.cumsum((x.astype(np.float64) ** 2).sum(axis=1))])
    i = np.arange(0, max(1, len(x) - largo + 1), paso)
    return (c[np.minimum(i + largo, len(x))] - c[i]) / largo


def sonoridad(x):
    """LUFS integrados, o None si es casi silencio."""
    e = _energia(_pesar(x), int(.4 * SR), int(.1 * SR)) + 1e-12
    e = e[e > 10 ** ((-70 + .691) / 10)]
    if not len(e):
        return None
    return float(-.691 + 10 * np.log10(e[e > e.mean() / 10].mean()))


def _brillo(x, activo):
    """Nivel (dB) alrededor de cada frecuencia, solo donde se canta."""
    y = x.mean(axis=1)[activo]
    f, p = welch(y, SR, nperseg=4096)
    return np.array([10 * np.log10(p[(f >= c / 1.25) & (f <= c * 1.25)].mean() + 1e-15) for c in FRECUENCIAS])


def igualar_voz(nueva, original, activo):
    """Ajusta la voz nueva a la original (mismo largo, estereo). «activo» dice en que muestras se canta."""
    if activo.sum() < SR:
        return nueva
    # 1. brillo: lo que le falta por encima de 500 Hz, comparado con el cuerpo de la voz
    falta = _brillo(original, activo) - _brillo(nueva, activo)
    cuerpo = lambda x: 10 * np.log10((_energia_banda(x, activo)) + 1e-15)
    falta = np.clip(falta - (cuerpo(original) - cuerpo(nueva)), -2 * (SUBE > 0), SUBE)
    falta = np.convolve(np.pad(falta, 1, mode="edge"), [.25, .5, .25], "valid")
    fir = firwin2(1023, [0, 350, *FRECUENCIAS, SR / 2], 10 ** (np.array([0, 0, *falta, 0]) / 20), fs=SR)
    nueva = fftconvolve(nueva, fir[:, None], mode="same", axes=0).astype(np.float32)
    # 2. volumen, como lo oye el oido, y siguiendo despacio las subidas y bajadas de la original
    largo, paso = int(1.5 * SR), int(.25 * SR)
    a, b = _energia(_pesar(original) * activo[:, None], largo, paso), _energia(_pesar(nueva) * activo[:, None], largo, paso)
    general = a.sum() / max(b.sum(), 1e-12)
    suelo = 1e-3 * max(a.max(), 1e-12)
    curva = np.where((a > suelo) & (b * general > suelo), 10 * np.log10((a + 1e-12) / (b * general + 1e-12)), 0)
    curva = uniform_filter1d(np.clip(curva, -3, 4), 3)
    ganancia = np.interp(np.arange(len(nueva)), np.arange(len(curva)) * paso + largo / 2, curva)
    nueva = nueva * (10 ** ((ganancia + 10 * np.log10(np.clip(general, 1 / 16, 16))) / 20))[:, None].astype(np.float32)
    # la curva mueve un poco el total: se deja exacto
    b = _energia(_pesar(nueva) * activo[:, None], largo, paso).sum()
    return nueva * np.float32(np.sqrt(np.clip(a.sum() / max(b, 1e-12), .5, 2)))


def _energia_banda(x, activo):
    f, p = welch(x.mean(axis=1)[activo], SR, nperseg=4096)
    return p[(f >= 250) & (f <= 800)].mean()


def limitar(x):
    """Baja solo los picos que se pasan, un instante, en vez de bajar la cancion entera."""
    pico = np.abs(x).max(axis=1)
    if pico.max() <= TECHO:
        return x
    n = int(.005 * SR) | 1
    g = minimum_filter1d(np.minimum(1, TECHO / np.maximum(pico, 1e-9)), 2 * n - 1)
    g = uniform_filter1d(uniform_filter1d(g, n), n)
    return np.clip(x * g[:, None], -TECHO, TECHO).astype(np.float32)


def juntar(voz, musica, db=0.0, objetivo=None):
    """La cancion, con la voz subida o bajada «db». Con «objetivo» (LUFS de la original) suena igual de fuerte que ella."""
    n = min(len(voz), len(musica))
    x = voz[:n] * np.float32(10 ** (db / 20)) + musica[:n]
    suena = sonoridad(x) if objetivo is not None else None
    if suena is not None:
        x = x * np.float32(10 ** (np.clip(objetivo - suena, -12, 12) / 20))
    return limitar(x)
