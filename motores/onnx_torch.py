"""Ejecuta con PyTorch las redes MDX-Net de Ultimate Vocal Remover (archivos .onnx), para usar la tarjeta grafica
sin instalar nada mas. Lee el archivo directamente; solo entiende las operaciones que usan estos modelos."""
import struct
import numpy as np
import torch
import torch.nn.functional as F


def _campos(b):
    """Recorre un mensaje protobuf: (numero de campo, valor)."""
    i, n = 0, len(b)

    def entero():
        nonlocal i
        r = s = 0
        while True:
            x = b[i]; i += 1
            r |= (x & 127) << s; s += 7
            if x < 128:
                return r
    while i < n:
        k = entero(); tipo = k & 7
        if tipo == 0:
            v = entero()
        elif tipo == 2:
            t = entero(); v = b[i:i + t]; i += t
        elif tipo == 5:
            v = struct.unpack("<f", b[i:i + 4])[0]; i += 4
        elif tipo == 1:
            v = b[i:i + 8]; i += 8
        else:
            raise ValueError("ONNX no reconocido")
        yield k >> 3, v


def _enteros(v):
    if isinstance(v, int):
        return [v]
    r, x, s = [], 0, 0
    for c in v:
        x |= (c & 127) << s; s += 7
        if c < 128:
            r.append(x); x = s = 0
    return r


def _tensor(b):
    dims, nombre, crudo, tipo = [], "", None, 1
    for c, v in _campos(b):
        if c == 1: dims += _enteros(v)
        elif c == 2: tipo = v
        elif c == 8: nombre = bytes(v).decode()
        elif c == 9: crudo = v
    if tipo != 1 or crudo is None:
        raise ValueError("Este modelo MDX usa un formato que Voxforma no conoce.")
    return nombre, torch.from_numpy(np.frombuffer(crudo, dtype="<f4").reshape(dims).copy())


class Red(torch.nn.Module):
    def __init__(self, ruta):
        super().__init__()
        with open(ruta, "rb") as f:
            grafo = next(v for c, v in _campos(memoryview(f.read())) if c == 7)
        self.nodos, self.pesos = [], {}
        for c, v in _campos(grafo):
            if c == 1:
                ent, sal, op, at = [], [], "", {}
                for c2, v2 in _campos(v):
                    if c2 == 1: ent.append(bytes(v2).decode())
                    elif c2 == 2: sal.append(bytes(v2).decode())
                    elif c2 == 4: op = bytes(v2).decode()
                    elif c2 == 5:
                        n, val, lista = "", None, []
                        for c3, v3 in _campos(v2):
                            if c3 == 1: n = bytes(v3).decode()
                            elif c3 in (2, 3): val = v3
                            elif c3 == 8: lista += _enteros(v3)
                        at[n] = lista or val
                if op not in OPS:
                    raise ValueError(f"Este modelo MDX usa una operación que Voxforma no conoce ({op}).")
                self.nodos.append((op, ent, sal[0], at))
            elif c == 5:
                n, t = _tensor(v)
                self.pesos[n] = t
            elif c == 12:
                self.salida = next(bytes(v2).decode() for c2, v2 in _campos(v) if c2 == 1)
        # la entrada es lo primero que se usa y no es un peso
        self.entrada = next(e for _, ent, _, _ in self.nodos for e in ent if e not in self.pesos)
        self.ultimo = {}
        for k, (_, ent, _, _) in enumerate(self.nodos):
            for e in ent: self.ultimo[e] = k

    def mover(self, a):
        self.pesos = {k: v.to(a) for k, v in self.pesos.items()}
        return self

    def forward(self, x):
        v = {self.entrada: x}
        for k, (op, ent, sal, at) in enumerate(self.nodos):
            v[sal] = OPS[op](at, *[self.pesos[e] if e in self.pesos else v[e] for e in ent])
            for e in ent:
                if self.ultimo[e] == k: v.pop(e, None)
        return v[self.salida]


def _conv(a, x, w, b=None):
    p = a["pads"]
    if p[:2] != p[2:]: raise ValueError("Relleno asimétrico no admitido")
    return F.conv2d(x, w, b, a["strides"], p[:2], a["dilations"], a["group"])


def _convt(a, x, w, b=None):
    return F.conv_transpose2d(x, w, b, a["strides"], a["pads"][:2], 0, a["group"], a["dilations"])


OPS = {"Conv": _conv, "ConvTranspose": _convt, "Relu": lambda a, x: F.relu(x), "MatMul": lambda a, x, y: x @ y,
       "Add": lambda a, x, y: x + y, "Mul": lambda a, x, y: x * y, "Transpose": lambda a, x: x.permute(a["perm"]),
       "BatchNormalization": lambda a, x, s, b, m, v: F.batch_norm(x, m, v, s, b, False, 0.1, a["epsilon"])}
