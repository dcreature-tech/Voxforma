"""Canal entre Voxforma y cada motor: una orden JSON por linea en stdin, respuestas JSON por linea en stdout.
Todo lo que impriman las librerias va a stderr (el registro), para que no se mezcle con las respuestas."""
import json, os, queue, sys, threading, time, traceback

_canal = os.fdopen(os.dup(1), "w", encoding="utf-8", newline="\n")
os.dup2(2, 1)
sys.stdout = sys.stderr
# Las ordenes se leen por una copia; la entrada estandar queda vacia para las librerias.
_ordenes = os.fdopen(os.dup(0), "rb", buffering=0)
_nada = os.open(os.devnull, os.O_RDONLY)
os.dup2(_nada, 0)
os.close(_nada)


def responder(**datos):
    _canal.write(json.dumps(datos, ensure_ascii=False) + "\n")
    _canal.flush()


alto = threading.Event()


class Aviso(Exception):
    """Error que se muestra tal cual a la persona."""


def explicar(error):
    texto = str(error)
    if isinstance(error, Aviso):
        return texto
    if "out of memory" in texto.lower():
        return ("La tarjeta gráfica se quedó sin memoria. Cierra otros programas que la usen "
                "(ComfyUI, juegos, Applio, el otro servidor de Qwen) y vuelve a intentarlo.")
    return f"{type(error).__name__}: {texto}"[:600]


def lineas():
    """Ordenes que van llegando. En Windows, una lectura en espera sobre el canal congela la carga de algunas
    librerias (numpy, faiss, torch) en los demas hilos: por eso se consulta si hay datos y solo entonces se lee."""
    if os.name != "nt":
        yield from _ordenes
        return
    import ctypes, msvcrt
    from ctypes import wintypes
    mirar = ctypes.WinDLL("kernel32", use_last_error=True).PeekNamedPipe
    mirar.argtypes = [wintypes.HANDLE, ctypes.c_void_p, wintypes.DWORD, ctypes.c_void_p, ctypes.POINTER(wintypes.DWORD), ctypes.c_void_p]
    canal, hay, resto = msvcrt.get_osfhandle(_ordenes.fileno()), wintypes.DWORD(), b""
    while mirar(canal, None, 0, None, ctypes.byref(hay), None):     # falla cuando Voxforma se cierra
        if not hay.value:
            time.sleep(0.05)
            continue
        resto += os.read(_ordenes.fileno(), hay.value)
        *completas, resto = resto.split(b"\n")
        yield from completas


def atender(ordenes):
    pendientes = queue.Queue()

    def leer():
        for linea in lineas():
            if linea.strip():
                p = json.loads(linea.decode("utf-8"))
                if p["orden"] == "terminar":    # llega mientras el motor trabaja: que acabe cuanto antes y guarde
                    alto.set()
                else:
                    pendientes.put(p)
        os._exit(0)  # Voxforma se cerro: soltar la tarjeta grafica enseguida

    threading.Thread(target=leer, daemon=True).start()
    while True:
        p = pendientes.get()
        nombre = p.pop("orden")
        try:
            responder(tipo="listo", datos=ordenes[nombre](**p) or {})
        except Exception as e:
            traceback.print_exc()
            responder(tipo="error", mensaje=explicar(e), memoria="out of memory" in str(e).lower())
