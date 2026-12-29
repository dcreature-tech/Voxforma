"""Cambia el tamano de la garganta de una voz (formantes) sin tocar la nota, el ritmo ni lo que dura. Solo numpy."""
import numpy as np


def cambiar(x, sr, factor):
    """factor > 1: garganta mas pequena, hacia voz de mujer; < 1: mas grande, hacia voz de hombre. Acepta mono o (muestras, canales)."""
    if abs(factor - 1) < 0.005 or not len(x):
        return x
    if x.ndim == 2:
        return np.stack([cambiar(c, sr, factor) for c in x.T], 1)
    n = 2 ** int(round(np.log2(sr * 0.043)))
    salto, v = n // 4, np.sin(np.pi * (np.arange(n) + 0.5) / n)
    y = np.pad(x, (n, 2 * n)).astype(np.float32)
    sale = np.zeros(len(y), np.float32)
    bins = np.arange(n // 2 + 1)
    q = np.minimum(np.arange(n), n - np.arange(n))      # retardo de cada punto del cepstro
    bajo, tope = int(sr / 1100), int(sr / 75)
    alto = np.clip((sr / 2 * 0.97 - bins * sr / n) / 2000, 0, 1)      # arriba del todo no hay de donde copiar: se deja igual
    de = np.minimum(bins / factor, n // 2)
    i0 = np.minimum(de.astype(int), n // 2 - 1)
    f = (de - i0).astype(np.float32)
    inicios = np.arange(0, len(y) - n, salto)
    for k in range(0, len(inicios), 256):
        ini = inicios[k:k + 256]
        S = np.fft.rfft(y[ini[:, None] + np.arange(n)] * v, axis=1)
        L = np.log(np.abs(S) + 1e-6)
        # detalle del molde: algo mas de medio ciclo de la nota de ese momento, para ver la garganta y no los armonicos
        c = np.fft.irfft(L, axis=1)[:, bajo:tope] * np.linspace(1, 1.5, tope - bajo)
        T = np.clip((c.argmax(1) + bajo) * 0.62, sr * 0.0010, sr * 0.0030)
        T = np.where(c.max(1) > 0.06, T, sr * 0.0022)
        T = np.median(np.stack([np.roll(T, d) for d in (-2, -1, 0, 1, 2)]), 0)[:, None]
        ventana = (0.5 + 0.5 * np.cos(np.pi * np.clip((q - T * 0.75) / (T * 0.5), 0, 1))).astype(np.float32)
        A = L
        for _ in range(6):                  # se apoya en los picos y no en los valles entre armonicos
            E = np.fft.rfft(np.fft.irfft(A, axis=1) * ventana, axis=1).real
            A = np.maximum(L, E)
        G = E[:, i0] * (1 - f) + E[:, i0 + 1] * f - E
        G = np.clip(G, -2.8, 2.1) * alto
        P = np.abs(S) ** 2
        Y = S * np.exp(G)
        Y *= np.sqrt(P.sum(1, keepdims=True) / (np.abs(Y ** 2).sum(1, keepdims=True) + 1e-9)).clip(0.25, 4)    # misma fuerza
        t = np.fft.irfft(Y, n, axis=1) * v / 2
        for j, i in enumerate(ini):
            sale[i:i + n] += t[j]
    return sale[n:n + len(x)]
