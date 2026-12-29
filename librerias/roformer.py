"""Mel-Band RoFormer, solo para usarlo (sin entrenar), con los mismos nombres de pesos que la version publicada.
Arquitectura: Wang, Lu y Won (2023); implementacion de referencia de Phil Wang (lucidrains, licencia MIT)."""
import torch
from torch import nn
import torch.nn.functional as F

SR, NFFT, SALTO, TROZO = 44100, 2048, 441, 352800


class Norma(nn.Module):
    def __init__(self, d):
        super().__init__()
        self.escala, self.gamma = d ** 0.5, nn.Parameter(torch.ones(d))

    def forward(self, x):
        return (F.normalize(x.float(), dim=-1) * self.escala * self.gamma).to(x.dtype)


class Giro(nn.Module):
    """Posicion rotatoria."""
    def __init__(self, d):
        super().__init__()
        self.freqs = nn.Parameter(torch.zeros(d // 2))

    def forward(self, x):
        a = (torch.arange(x.shape[-2], device=x.device)[:, None] * self.freqs.float()).repeat_interleave(2, -1)
        y = x.float()
        g = torch.stack((-y[..., 1::2], y[..., ::2]), -1).flatten(-2)
        return (y * a.cos() + g * a.sin()).to(x.dtype)


class Atencion(nn.Module):
    def __init__(self, d, cabezas=8, dc=64):
        super().__init__()
        self.cabezas = cabezas
        self.rotary_embed, self.norm = Giro(dc), Norma(d)
        self.to_qkv, self.to_gates = nn.Linear(d, cabezas * dc * 3, bias=False), nn.Linear(d, cabezas)
        self.to_out = nn.Sequential(nn.Linear(cabezas * dc, d, bias=False))

    def forward(self, x):
        x = self.norm(x)
        b, n, _ = x.shape
        q, k, v = self.to_qkv(x).view(b, n, 3, self.cabezas, -1).permute(2, 0, 3, 1, 4)
        y = F.scaled_dot_product_attention(self.rotary_embed(q), self.rotary_embed(k), v)
        y = y * self.to_gates(x).transpose(1, 2)[..., None].sigmoid()
        return self.to_out(y.transpose(1, 2).reshape(b, n, -1))


class Avance(nn.Module):
    def __init__(self, d):
        super().__init__()
        self.net = nn.Sequential(Norma(d), nn.Linear(d, d * 4), nn.GELU(), nn.Identity(), nn.Linear(d * 4, d))

    def forward(self, x):
        return self.net(x)


class Transformador(nn.Module):
    def __init__(self, d):
        super().__init__()
        self.layers = nn.ModuleList([nn.ModuleList([Atencion(d), Avance(d)])])
        self.norm = Norma(d)

    def forward(self, x):
        for a, f in self.layers:
            x = a(x) + x
            x = f(x) + x
        return self.norm(x)


class Bandas(nn.Module):
    def __init__(self, d, entradas):
        super().__init__()
        self.entradas = entradas
        self.to_features = nn.ModuleList([nn.Sequential(Norma(e), nn.Linear(e, d)) for e in entradas])

    def forward(self, x):
        return torch.stack([f(p) for p, f in zip(x.split(self.entradas, -1), self.to_features)], -2)


class Mascara(nn.Module):
    def __init__(self, d, entradas, ancho=4):
        super().__init__()
        h = d * ancho
        self.to_freqs = nn.ModuleList([nn.Sequential(nn.Sequential(nn.Linear(d, h), nn.Tanh(), nn.Linear(h, h), nn.Tanh(), nn.Linear(h, e * 2)), nn.GLU(-1)) for e in entradas])

    def forward(self, x):
        return torch.cat([f(p) for p, f in zip(x.unbind(-2), self.to_freqs)], -1)


class MelBandRoformer(nn.Module):
    def __init__(self, d=384, capas=6, bandas=60):
        super().__init__()
        import librosa
        mel = torch.from_numpy(librosa.filters.mel(sr=SR, n_fft=NFFT, n_mels=bandas))
        mel[0, 0] = mel[-1, -1] = 1.0
        usa = mel > 0
        f = torch.arange(NFFT // 2 + 1).expand(bandas, -1)[usa]
        self.register_buffer("indices", (f[:, None] * 2 + torch.arange(2)).flatten(), persistent=False)
        self.register_buffer("veces", usa.sum(0).repeat_interleave(2).float(), persistent=False)
        entradas = [4 * n for n in usa.sum(1).tolist()]
        self.layers = nn.ModuleList([nn.ModuleList([Transformador(d), Transformador(d)]) for _ in range(capas)])
        self.band_split = Bandas(d, entradas)
        self.mask_estimators = nn.ModuleList([Mascara(d, entradas)])

    def forward(self, x):
        """x: (2, muestras). Devuelve la pista que el modelo aprendio a sacar."""
        v = torch.hann_window(NFFT, device=x.device)
        e = torch.stft(x, NFFT, SALTO, window=v, return_complex=True)           # canal, frecuencia, tiempo
        e = e.transpose(0, 1).flatten(0, 1)                                    # frecuencia y canal intercalados
        with torch.autocast(x.device.type, dtype=torch.float16, enabled=x.device.type == "cuda"):
            y = torch.view_as_real(e[self.indices]).permute(1, 0, 2).flatten(1)
            y = self.band_split(y)                                             # tiempo, banda, rasgos
            for t, f in self.layers:
                y = f(t(y.transpose(0, 1)).transpose(0, 1))
            m = self.mask_estimators[0](y)
        m = torch.view_as_complex(m.float().view(m.shape[0], -1, 2).transpose(0, 1).contiguous())
        suma = torch.zeros_like(e).index_add_(0, self.indices, m)
        e = e * (suma / self.veces[:, None])
        return torch.istft(e.view(-1, 2, e.shape[-1]).transpose(0, 1), NFFT, SALTO, window=v, length=x.shape[-1])
