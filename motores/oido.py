"""Escribe lo que se dice en un audio corto (hasta 30 s) con Whisper large-v3-turbo, de OpenAI. Solo hace falta el archivo de pesos:
la forma de la red va aqui y las palabras en oido.tiktoken (del paquete openai-whisper, licencia MIT)."""
import base64
from pathlib import Path

PALABRAS = Path(__file__).with_name("oido.tiktoken")
# Numeros con significado especial, detras de las palabras
FIN, INICIO, IDIOMA_1, IDIOMA_N, ESCRIBIR, SIN_TIEMPOS = 50257, 50258, 50259, 50358, 50360, 50364
FORMA = dict(vocab_size=51866, num_mel_bins=128, d_model=1280, encoder_layers=32, encoder_attention_heads=20, decoder_layers=4, decoder_attention_heads=20,
             encoder_ffn_dim=5120, decoder_ffn_dim=5120, max_source_positions=1500, max_target_positions=448, activation_function="gelu",
             pad_token_id=FIN, bos_token_id=FIN, eos_token_id=FIN, decoder_start_token_id=INICIO)


def cargar(ruta):
    import torch
    from safetensors.torch import load_file
    from transformers import WhisperConfig, WhisperForConditionalGeneration
    gpu = torch.cuda.is_available()
    with torch.device("meta"):
        red = WhisperForConditionalGeneration._from_config(WhisperConfig(**FORMA), attn_implementation="sdpa")
    pesos = load_file(str(ruta), device="cuda" if gpu else "cpu")
    if not gpu:
        pesos = {k: v.float() for k, v in pesos.items()}
    falta = red.load_state_dict(pesos, strict=False, assign=True)
    if set(falta.missing_keys) - {"proj_out.weight"} or falta.unexpected_keys:
        raise RuntimeError(f"El modelo que escucha no encaja: {falta}")
    red.proj_out.weight = red.model.decoder.embed_tokens.weight
    return red.eval()


def escuchar(red, audio):
    """Devuelve el texto, o "" si no se entiende nada."""
    import librosa, numpy as np, torch
    from transformers import WhisperFeatureExtractor
    x, _ = librosa.load(audio, sr=16000, mono=True)
    eq, tipo = red.device, red.dtype
    rasgos = WhisperFeatureExtractor(feature_size=128)(x[:16000 * 30], sampling_rate=16000, return_tensors="pt").input_features.to(eq, tipo)
    with torch.inference_mode():
        oido = red.model.encoder(rasgos)

        def seguir(fichas, memoria):
            r = red(encoder_outputs=oido, decoder_input_ids=torch.tensor([fichas], device=eq), past_key_values=memoria, use_cache=True)
            return r.logits[0, -1].float(), r.past_key_values
        nota, _ = seguir([INICIO], None)
        idioma = IDIOMA_1 + int(nota[IDIOMA_1:IDIOMA_N + 1].argmax())
        nota, memoria = seguir([INICIO, idioma, ESCRIBIR, SIN_TIEMPOS], None)
        salida, seguro = [], []
        while len(salida) < 440:
            nota[FIN + 1:] = -float("inf")          # solo palabras
            if not salida:
                nota[FIN] = nota[220] = -float("inf")
            p = nota.log_softmax(-1)
            n = int(p.argmax())
            seguro.append(float(p[n]))
            if n == FIN:
                break
            salida.append(n)
            # sin voz clara a veces repite lo mismo sin parar
            if any(len(salida) >= k * 4 and salida[-k:] * 4 == salida[-k * 4:] for k in range(1, 13)):
                salida = salida[:-k_repetida(salida) * 3]
                break
            nota, memoria = seguir([n], memoria)
    # con silencio, ruido o musica se inventa una palabra o dos, pero sin seguridad
    if not salida or np.mean(seguro) < (-.35 if len(salida) <= 3 else -.9):
        return ""
    palabras = {int(n): base64.b64decode(t) for t, n in (l.split() for l in PALABRAS.read_text().splitlines() if l)}
    return b"".join(palabras[n] for n in salida).decode("utf-8", errors="ignore").strip()


def k_repetida(s):
    return next(k for k in range(1, 13) if len(s) >= k * 4 and s[-k:] * 4 == s[-k * 4:])
