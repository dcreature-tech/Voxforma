"""Voxforma: une Qwen3-TTS (inventar y clonar voces), Applio (cambiar la voz con modelos RVC)
y los modelos de Ultimate Vocal Remover (separar voz y musica).
Cada motor corre en su propio proceso; este servidor los coordina y sirve la interfaz, solo en esta PC."""
import hashlib, json, os, queue, re, secrets, shutil, socket, subprocess, sys, threading, time, urllib.request, webbrowser, zipfile
from datetime import datetime
from pathlib import Path
from motores import formantes
from motores.funciones import FUNCIONES, borrar_sobrantes, descarga_de, guardar_quitadas, instaladas, libera, pendiente, quitadas, tarjeta_antigua
from motores.idioma import IDIOMAS_VENTANA, idioma_sistema
from motores.mezcla import VOZ_BASE, igualar_voz, juntar, limitar, sonoridad

BASE = Path(__file__).resolve().parent
os.makedirs(BASE / "registro", exist_ok=True)
if sys.stdout is None or "--registro" in sys.argv:   # con pythonw no hay consola
    sys.stdout = sys.stderr = open(BASE / "registro" / "voxforma.txt", "w", encoding="utf-8", buffering=1)

CONFIG = json.loads((BASE / "config.json").read_text(encoding="utf-8-sig"))
PUERTO = int(CONFIG.get("puerto", 7870))
PROPIO = "applio" not in CONFIG or (BASE / "python").is_dir()      # todo esta dentro de la carpeta Voxforma
if PROPIO:
    APPLIO, MODELOS_VOZ, VOCES_RVC, SEPARAR = BASE / "modelos/conversion", BASE / "modelos/voz", BASE / "voces RVC", BASE / "modelos/separar"
else:
    APPLIO, MODELOS_VOZ, VOCES_RVC, SEPARAR = Path(CONFIG["applio"]), Path(CONFIG["qwen"]) / "modelos", Path(CONFIG["applio"]) / "logs", None
UVR = Path(CONFIG.get("uvr") or Path(os.environ.get("LOCALAPPDATA", "")) / "Programs" / "Ultimate Vocal Remover")
WINDOWS = os.name == "nt"
SIN_VENTANA = 0x08000000 if WINDOWS else 0
DIRECCION = f"http://127.0.0.1:{PUERTO}"


# ---------------------------------------------------------------- ajustes de la persona
OPCIONES = {"idioma": IDIOMAS_VENTANA, "tema": ("oscuro", "claro", "sistema", "oceano", "ciruela", "original", "miaupuchino", "manzana", "lavanda", "crepusculo",
            "norteno", "daiquiri", "tako", "turquesa", "marea", "yinyang", "yotsuba", "tokyo", "monocromo"), "negro": (False, True), "texto": (1, 0.85, 1.15, 1.3),
            "ventana": ("maximizada", "normal"), "sonido": (False, True), "soltar": (10, 2, 30), "fondo": (False, True)}      # la primera es la de fabrica
ARCHIVO_AJUSTES = BASE / "ajustes.json"


def leer_ajustes():
    try:
        d = json.loads(ARCHIVO_AJUSTES.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        d = {}
    fabrica = {**{k: v[0] for k, v in OPCIONES.items()}, "idioma": idioma_sistema()}       # la primera vez, el idioma del sistema
    return {k: d[k] if isinstance(d, dict) and d.get(k) in v else fabrica[k] for k, v in OPCIONES.items()}


AJUSTES = leer_ajustes()
NOMBRES_ARCHIVOS = (("Abrir Voxforma.bat", "Open Voxforma.bat"), ("Crear acceso directo en el escritorio.bat", "Create desktop shortcut.bat"))


def poner_idioma_archivos():
    """Los archivos que se ven en la carpeta (los de abrir y la guia de la terminal) estan en espanol o, con cualquier otro idioma, en ingles."""
    k = 0 if AJUSTES["idioma"] == "es" else 1
    try:
        for par in NOMBRES_ARCHIVOS:
            if (BASE / par[1 - k]).is_file():
                os.replace(BASE / par[1 - k], BASE / par[k])
        for origen, destino in ((f"leeme_{('es', 'en')[k]}.md", ("LEEME.md", "README.md")[k]), (f"guia_{('es', 'en')[k]}.md", "TERMINAL.md")):
            texto, destino = (BASE / "librerias" / origen).read_bytes(), BASE / destino
            if not destino.is_file() or destino.read_bytes() != texto:
                destino.write_bytes(texto)
        (BASE / ("LEEME.md", "README.md")[1 - k]).unlink(missing_ok=True)
    except OSError as e:
        print("No pude cambiar el idioma de los archivos:", e)



def arrancar_con_windows(si):
    """Con «fondo», Windows enciende Voxforma al iniciar sesion, sin ventana. Se apunta en la lista normal de programas de inicio."""
    if not WINDOWS:
        return
    import winreg
    with winreg.CreateKey(winreg.HKEY_CURRENT_USER, r"Software\Microsoft\Windows\CurrentVersion\Run") as k:
        for viejo in ("Timbre",) if si else ("Timbre", "Voxforma"):
            try:
                winreg.DeleteValue(k, viejo)
            except FileNotFoundError:
                pass
        if si:
            winreg.SetValueEx(k, "Voxforma", 0, winreg.REG_SZ, f'"{BASE / "python" / "pythonw.exe"}" "{BASE / "servidor.py"}" --sin-ventana')


def ventanas_voxforma():
    """Ventanas de la interfaz que hay abiertas (las de Edge o Chrome que se titulan exactamente Voxforma)."""
    import ctypes
    from ctypes import wintypes
    u, halladas = ctypes.WinDLL("user32"), set()
    tipo = ctypes.WINFUNCTYPE(wintypes.BOOL, wintypes.HWND, wintypes.LPARAM)
    u.GetWindowTextW.argtypes = u.GetClassNameW.argtypes = (wintypes.HWND, wintypes.LPWSTR, ctypes.c_int)
    u.IsWindowVisible.argtypes = (wintypes.HWND,)
    u.EnumWindows.argtypes = (tipo, wintypes.LPARAM)

    def mirar(h, _):
        t, c = ctypes.create_unicode_buffer(64), ctypes.create_unicode_buffer(64)
        u.GetWindowTextW(h, t, 64)
        u.GetClassNameW(h, c, 64)
        if t.value == "Voxforma" and c.value.startswith("Chrome_WidgetWin") and u.IsWindowVisible(h):
            halladas.add(h)
        return True
    u.EnumWindows(tipo(mirar), 0)
    return halladas


def maximizar_nueva(antes):
    """Edge recuerda el ultimo tamano e ignora la orden de abrir maximizado: se maximiza la ventana en cuanto aparece."""
    import ctypes
    from ctypes import wintypes
    mostrar = ctypes.WinDLL("user32").ShowWindow
    mostrar.argtypes = (wintypes.HWND, ctypes.c_int)
    for _ in range(100):
        nuevas = ventanas_voxforma() - antes
        for h in nuevas:
            mostrar(h, 3)
        if nuevas:
            return
        time.sleep(0.1)


def abrir_ventana():
    """Abre la interfaz en una ventana propia (Edge o Chrome sin pestañas); si no hay, en el navegador."""
    if "--sin-ventana" in sys.argv:
        return
    grande = WINDOWS and leer_ajustes()["ventana"] == "maximizada"
    antes = ventanas_voxforma() if grande else set()
    for raiz in filter(None, (os.environ.get(v) for v in ("ProgramFiles(x86)", "ProgramFiles", "LocalAppData"))):
        for exe in (r"Microsoft\Edge\Application\msedge.exe", r"Google\Chrome\Application\chrome.exe"):
            if os.path.isfile(os.path.join(raiz, exe)):
                subprocess.Popen([os.path.join(raiz, exe), f"--app={DIRECCION}", "--window-size=1320,900", *(["--start-maximized"] if grande else [])], cwd=raiz)
                if grande:
                    maximizar_nueva(antes)
                return
    webbrowser.open(DIRECCION)


def ocupado(puerto):
    with socket.socket() as s:
        s.settimeout(0.4)
        return s.connect_ex(("127.0.0.1", puerto)) == 0


VERSION = str(Path(__file__).stat().st_mtime_ns)


def cerrar_version_vieja():
    """Voxforma sigue unos minutos en segundo plano al cerrar su ventana. Si desde entonces se actualizo, lo reinicia."""
    try:
        with urllib.request.urlopen(DIRECCION + "/api/estado", timeout=5) as r:
            e = json.load(r)
        if "trabajo" not in e or e["trabajo"] or (e.get("descarga") or {}).get("activa") or e.get("version") == VERSION:
            return False
        import psutil
        for c in psutil.net_connections("tcp"):
            if c.laddr and c.laddr.port == PUERTO and c.status == psutil.CONN_LISTEN and c.pid and c.pid != os.getpid():
                p = psutil.Process(c.pid)
                if any(os.path.basename(a) == "servidor.py" for a in p.cmdline()):
                    p.terminate()
                    p.wait(10)
                    return True
    except Exception as e:
        print("No pude reiniciar la version anterior:", e)
    return False


if __name__ == "__main__" and ocupado(PUERTO) and not cerrar_version_vieja():   # ya estaba abierto
    if "--sin-ventana" not in sys.argv:
        abrir_ventana()
    sys.exit()


# ---------------------------------------------------------------- mudanza: el programa se llamaba Timbre
MUDAR = r"""
$ErrorActionPreference = 'Stop'
$de = $env:VF_DE; $a = $env:VF_A; $ok = $false; $fallo = ''
Set-Location $env:SystemRoot
for ($i = 0; $i -lt 24; $i++) {
  Get-Process | Where-Object { $_.Path -and $_.Path.StartsWith($de + '\', 'OrdinalIgnoreCase') } | Stop-Process -Force -ErrorAction SilentlyContinue
  try { [IO.Directory]::Move($de, $a); $ok = $true; break } catch { $fallo = $_.Exception.Message; Start-Sleep -Milliseconds 500 }
}
$base = $de; $mas = ' --sin-mudar'
if ($ok) { $base = $a; $mas = '' }
Set-Content -Path (Join-Path $base 'registro\mudanza.txt') -Value "movida=$ok intentos=$i $fallo" -Encoding UTF8
$q = [char]34
Start-Process -FilePath (Join-Path $base 'python\pythonw.exe') -ArgumentList ($q + (Join-Path $base 'servidor.py') + $q + ' ' + $env:VF_ARGS + $mas) -WorkingDirectory $base
"""
ACCESO = r"""
$e = [Environment]::GetFolderPath('Desktop'); $viejo = Join-Path $e 'Timbre.lnk'; $b = $env:VF_A
if (Test-Path $viejo) {
  $s = (New-Object -ComObject WScript.Shell).CreateShortcut((Join-Path $e 'Voxforma.lnk'))
  $s.TargetPath = Join-Path $b 'python\pythonw.exe'; $s.Arguments = [char]34 + (Join-Path $b 'servidor.py') + [char]34
  $s.WorkingDirectory = $b; $s.IconLocation = Join-Path $b 'voxforma.ico'; $s.Save()
  Remove-Item $viejo
}
"""


def powershell(guion, **variables):
    import base64
    return subprocess.Popen(["powershell.exe", "-NoProfile", "-NonInteractive", "-ExecutionPolicy", "Bypass", "-EncodedCommand", base64.b64encode(guion.encode("utf-16-le")).decode()],
                            cwd=os.environ.get("SystemRoot", "C:\\"), env={**os.environ, **variables}, creationflags=SIN_VENTANA,
                            stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)


def acabar_mudanza():
    """Ya en la carpeta nueva: quita los archivos con el nombre viejo y pone al dia el acceso directo y el inicio con Windows."""
    if not (BASE / "timbre.py").is_file():
        return
    try:
        arrancar_con_windows(AJUSTES["fondo"])
        powershell(ACCESO, VF_A=str(BASE)).wait(60)
        for n in ("Abrir Timbre.bat", "timbre.cmd", "timbre.ico", "registro/timbre.txt", "timbre.py"):
            (BASE / n).unlink(missing_ok=True)
    except Exception as e:
        print("Mudanza:", e)


if __name__ == "__main__" and WINDOWS and PROPIO:
    if BASE.name != "Timbre":
        acabar_mudanza()
    elif "--sin-mudar" not in sys.argv and not (BASE.parent / "Voxforma").exists():
        powershell(MUDAR, VF_DE=str(BASE), VF_A=str(BASE.parent / "Voxforma"), VF_ARGS=" ".join(a for a in sys.argv[1:] if a.startswith("--")))
        sys.exit()

import numpy as np
import soundfile as sf
import uvicorn
from fastapi import FastAPI, Request, UploadFile
from fastapi.responses import FileResponse, HTMLResponse, JSONResponse
from fastapi.staticfiles import StaticFiles

SALIDAS, VOCES, TEMP = BASE / "salidas", BASE / "voces", BASE / "temporales"
DATOS = SALIDAS / "datos"
CARPETA_ENTRENO = TEMP / "entreno"
ESTADO_ENTRENO = CARPETA_ENTRENO / "estado.json"


def vaciar_temporales():
    """Al arrancar se borra todo lo temporal, menos el ultimo audio preparado para entrenar si es de estos dias."""
    guardado, conservar = None, set()
    try:
        d = json.loads(ESTADO_ENTRENO.read_text(encoding="utf-8"))
        originales = [TEMP / f"{a['id']}.wav" for a in d["entreno"]["lista"]]
        if time.time() - ESTADO_ENTRENO.stat().st_mtime < 3 * 86400 and all(Path(f).is_file() for f in (*originales, *d["limpias"], CARPETA_ENTRENO / d["entreno"]["archivo"])):
            guardado, conservar = d, {CARPETA_ENTRENO, *originales}
    except (OSError, ValueError, KeyError, TypeError):
        pass
    for f in TEMP.iterdir() if TEMP.is_dir() else []:
        if f not in conservar:
            shutil.rmtree(f, ignore_errors=True) if f.is_dir() else f.unlink(missing_ok=True)
    return guardado


RECUPERADO = vaciar_temporales()
for c in (DATOS, VOCES, TEMP):
    c.mkdir(parents=True, exist_ok=True)

IDIOMAS = {"Spanish", "English", "Portuguese", "French", "Italian", "German", "Japanese", "Korean", "Chinese", "Russian", "Auto"}


class Problema(Exception):
    pass


class Cancelado(Exception):
    pass


# ---------------------------------------------------------------- motores
def primero_que_exista(*rutas):
    return next((str(r) for r in rutas if r.is_file()), None)


class Motor:
    sin_tarjeta = None

    def __init__(self, nombre, python, script, raiz):
        self.nombre, self.python, self.script, self.raiz = nombre, python, script, raiz
        self.proceso, self.cargado, self.usado = None, False, 0.0
        self.registro = BASE / "registro" / f"{script.stem}.txt"

    def vivo(self):
        return self.proceso is not None and self.proceso.poll() is None

    def arrancar(self):
        if self.vivo():
            return
        if not self.python:
            raise Problema(f"Falta {self.nombre} en la carpeta de Voxforma.")
        entorno = {**os.environ, "PYTHONIOENCODING": "utf-8", "PYTHONUTF8": "1", "HF_HUB_OFFLINE": "1", "PYTHONNOUSERSITE": "1",
                   "PATH": str(APPLIO) + os.pathsep + os.environ.get("PATH", "")}
        if Motor.sin_tarjeta is None:       # con una tarjeta demasiado antigua PyTorch falla a mitad: mejor que ni la use
            Motor.sin_tarjeta = tarjeta_antigua()
        if Motor.sin_tarjeta:
            entorno["CUDA_VISIBLE_DEVICES"] = "-1"
        with open(self.registro, "w", encoding="utf-8") as r:
            self.proceso = subprocess.Popen([self.python, "-u", str(self.script), str(self.raiz)], stdin=subprocess.PIPE,
                                            stdout=subprocess.PIPE, stderr=r, env=entorno, creationflags=SIN_VENTANA)
        self.respuestas = queue.Queue()
        threading.Thread(target=self._leer, args=(self.proceso, self.respuestas), daemon=True).start()

    @staticmethod
    def _leer(proceso, cola):
        for linea in proceso.stdout:
            try:
                cola.put(json.loads(linea))
            except ValueError:
                pass
        cola.put({"tipo": "fin"})

    def pedir(self, orden, al_avanzar=lambda r: None, **datos):
        self.arrancar()
        self.usado = time.time()
        if orden != "liberar":
            self.cargado = True
        try:
            self.proceso.stdin.write((json.dumps({"orden": orden, **datos}) + "\n").encode())
            self.proceso.stdin.flush()
        except OSError:
            pass
        while True:
            r = self.respuestas.get()
            self.usado = time.time()
            if r["tipo"] == "etapa":
                al_avanzar(r)
            elif r["tipo"] == "listo":
                if orden == "liberar":
                    self.cargado = False
                return r["datos"]
            elif r["tipo"] == "error":
                if r.get("memoria"):
                    self.matar()
                raise Problema(r["mensaje"])
            else:
                self.cargado = False
                raise Problema(f"{self.nombre} se cerró de golpe. El detalle está en la carpeta registro, archivo {self.registro.name}.")

    def mandar(self, orden):
        """Un aviso para un motor que esta trabajando; no espera respuesta."""
        if self.vivo():
            self.proceso.stdin.write((json.dumps({"orden": orden}) + "\n").encode())
            self.proceso.stdin.flush()

    def liberar(self):
        if self.vivo() and self.cargado:
            self.pedir("liberar")

    def matar(self):
        if self.vivo():
            self.proceso.kill()
            self.proceso.wait()
        self.cargado = False


PYTHON = str(Path(sys.executable).with_name("python.exe")) if WINDOWS else sys.executable
qwen = Motor("el motor de voz", PYTHON, Path(os.environ.get("VOXFORMA_MOTOR_QWEN", BASE / "motores/motor_qwen.py")), MODELOS_VOZ)
rvc = Motor("el cambio de voz", (PYTHON if PROPIO else primero_que_exista(APPLIO / "env/python.exe")) if (APPLIO / "rvc").is_dir() else None, BASE / "motores/motor_rvc.py", APPLIO)
uvr = Motor("el separador", PYTHON, BASE / "motores/motor_uvr.py", SEPARAR if SEPARAR and SEPARAR.is_dir() else UVR)
entrenador = Motor("el entrenador", PYTHON if (APPLIO / "rvc").is_dir() else None, BASE / "motores/motor_entrenar.py", APPLIO)
MOTORES = (qwen, rvc, uvr, entrenador)
if PROPIO and quitadas(BASE):       # por si Windows no dejo borrar algo al quitar una funcion
    borrar_sobrantes(BASE, set(FUNCIONES) - quitadas(BASE) | {pendiente(BASE)})


def funciones_puestas():
    return instaladas(BASE) if PROPIO else list(FUNCIONES)


def hace_falta(f):
    if f not in funciones_puestas():
        raise Problema(f"La función {f.capitalize()} no está instalada. Puedes añadirla en Ajustes.")


def dejar_solo(motor):
    """En 8 GB no caben dos motores a la vez."""
    for m in MOTORES:
        if m is not motor:
            m.liberar()


FFMPEG = primero_que_exista(APPLIO / "ffmpeg.exe") or shutil.which("ffmpeg")


# ---------------------------------------------------------------- audio
def ffmpeg(entrada, salida, *opciones):
    if not FFMPEG:
        raise Problema("No encuentro ffmpeg.exe en modelos\\conversion.")
    r = subprocess.run([FFMPEG, "-y", "-v", "error", "-i", str(entrada), "-vn", *opciones, str(salida)],
                       capture_output=True, creationflags=SIN_VENTANA, stdin=subprocess.DEVNULL)
    if r.returncode or not Path(salida).is_file():
        raise Problema("No pude leer ese archivo como audio. Prueba con WAV, MP3, M4A, OGG o un video con sonido.")


def medir(ruta, barras=180):
    x, sr = sf.read(str(ruta), dtype="float32", always_2d=True)
    x = np.abs(x).max(axis=1)
    if not len(x):
        return 0.0, [0] * barras
    cortes = np.linspace(0, len(x), barras + 1).astype(int)
    p = np.array([x[a:max(b, a + 1)].max() if a < len(x) else 0 for a, b in zip(cortes[:-1], cortes[1:])])
    return round(len(x) / sr, 2), [round(float(v), 3) for v in p / max(float(p.max()), 1e-4)]


ES_ID = re.compile(r"[0-9a-z_]{6,40}")


def ruta_id(carpeta, id_, sufijo):
    if not isinstance(id_, str) or not ES_ID.fullmatch(id_):
        raise Problema("Identificador no válido.")
    r = carpeta / f"{id_}{sufijo}"
    if not r.exists():
        raise Problema("Ese audio ya no existe. Vuelve a elegirlo.")
    return r


def nuevo_id():
    return datetime.now().strftime("%Y%m%d_%H%M%S_") + secrets.token_hex(2)


def leer_json(r):
    return json.loads(r.read_text(encoding="utf-8"))


def reemplazar(tmp, r):
    """Windows no deja reemplazar un archivo mientras alguien lo lee: se espera un poco a que lo suelte."""
    for intento in range(60):
        try:
            return os.replace(tmp, r)
        except PermissionError:
            if intento == 59:
                raise
            time.sleep(0.05)


def quitar(r):
    """Borra un archivo. Igual que al reemplazar: si alguien lo esta leyendo, se espera un poco."""
    for intento in range(60):
        try:
            return r.unlink(missing_ok=True)
        except PermissionError:
            if intento == 59:
                raise Problema("Otro programa está usando ese audio. Ciérralo y vuelve a borrarlo.")
            time.sleep(0.05)


def guardar_json(r, d):
    tmp = r.with_suffix(".tmp")
    tmp.write_text(json.dumps(d, ensure_ascii=False, indent=1), encoding="utf-8")
    reemplazar(tmp, r)


# ---------------------------------------------------------------- voces RVC
def nombre_voz(nombre, archivo):
    """«PerlaLat400e» se lee «Perla Lat 400e». Si las epocas solo estan en el nombre del archivo, se toman de ahi."""
    nombre = re.sub(r"_\d+s$", "", nombre)
    epocas = re.search(r"[a-z_ ](\d+)e$", nombre, re.I) or re.search(r"[a-z_ ](\d+)e(?:_\d+s)?$", archivo, re.I)
    if epocas and not re.search(r"\d+e\b(?!$)|\d+e_", nombre):
        nombre = re.sub(r"[_ ]?\d+e$", "", nombre) + f" {epocas[1]}e"
    return re.sub(r"(?<=[a-záéíóú])(?=[A-Z])", " ", nombre).replace("_", " ").strip()


def voces_applio():
    """Cada .pth de la carpeta de voces, este suelto, en su carpeta o en una carpeta dentro de otra."""
    grupos, voces = {}, {}
    if not VOCES_RVC.is_dir():
        return voces
    for patron in ("*.pth", "*/*.pth", "*/*/*.pth"):
        for m in VOCES_RVC.glob(patron):
            raiz = m.relative_to(VOCES_RVC).parts[0]
            if not re.match(r"[GD]_", m.name) and raiz not in ("zips", "reference") and not raiz.startswith("mute"):
                grupos.setdefault(m.parent, []).append(m)
    for carpeta, modelos in grupos.items():
        suelta = carpeta == VOCES_RVC
        indices = sorted(carpeta.glob("*.index"), key=lambda i: "added" not in i.name)
        for m in sorted(modelos, key=lambda m: m.stat().st_mtime, reverse=True):
            clave = m.relative_to(VOCES_RVC).as_posix()
            nombre = m.stem if suelta else carpeta.name if len(modelos) == 1 else f"{carpeta.name} ({m.stem})"
            nombre = nombre_voz(nombre, m.stem)
            propio = [i for i in indices if m.stem.lower() in i.stem.lower()]
            indice = propio[0] if propio else indices[0] if indices and not suelta else None
            voces[clave] = {"id": clave, "nombre": nombre or carpeta.name, "modelo": str(m), "indice": str(indice or "")}
    return dict(sorted(voces.items(), key=lambda v: v[1]["nombre"].lower()))


# ---------------------------------------------------------------- modelos de Ultimate Vocal Remover
TAREAS = {"voz": "Voz y música", "pistas": "Voz e instrumentos", "eco": "Sin eco", "ruido": "Sin ruido", "coros": "Voz, coros y música", "personas": "Una pista por persona"}
MODELO_COROS = "8d306349be961bd1de6b02ee598920b3"      # Mel-Band RoFormer Karaoke, de aufr33 y viperx
huellas = {}


def huella(ruta):
    """UVR reconoce cada modelo por el md5 de sus ultimos 10 MB."""
    s = ruta.stat()
    clave = (str(ruta), s.st_mtime, s.st_size)
    if clave not in huellas:
        with open(ruta, "rb") as f:
            f.seek(max(0, s.st_size - 10000 * 1024))
            huellas[clave] = hashlib.md5(f.read()).hexdigest()
    return huellas[clave]


def modelos_uvr():
    """Los de Voxforma y, si UVR sigue instalado, los que se hayan descargado alli despues."""
    lista = []
    for raiz in filter(None, (SEPARAR, UVR)):
        for m in modelos_en(raiz / "models"):
            if m["id"] not in {x["id"] for x in lista}:
                lista.append(m)
    if HUELLAS.is_file() and any(m["tarea"] == "voz" for m in lista):
        lista.append({"id": "huellas", "nombre": "WeSpeaker ResNet34", "tarea": "personas", "ruta": str(HUELLAS), "familia": "huellas", "datos": None})
    return lista


def modelos_en(raiz):
    lista = []
    for familia, carpeta, patron in (("mdx", "MDX_Net_Models", "*.onnx"), ("vr", "VR_Models", "*.pth")):
        ficha = raiz / carpeta / "model_data" / "model_data.json"
        if not ficha.is_file():
            continue
        fichas = leer_json(ficha)
        for m in sorted((raiz / carpeta).glob(patron), key=lambda m: ("Inst_HQ" not in m.name, m.name)):
            d = fichas.get(huella(m))
            if not d or d.get("is_karaoke") or "config_yaml" in d or (familia == "mdx" and "compensate" not in d):
                continue
            tipo = str(d.get("primary_stem", ""))
            tarea = "voz" if tipo in ("Vocals", "Instrumental") else "eco" if "Reverb" in tipo or "Echo" in tipo else "ruido" if "Noise" in tipo else None
            if tarea:
                lista.append({"id": f"{carpeta}/{m.name}", "nombre": m.stem.replace("_", " "), "tarea": tarea, "ruta": str(m), "familia": familia, "datos": d})
    for m in sorted((raiz / "MDX_Net_Models").glob("*.ckpt")):
        if huella(m) == MODELO_COROS:
            lista.append({"id": f"MDX_Net_Models/{m.name}", "nombre": "Mel RoFormer Karaoke", "tarea": "coros", "ruta": str(m), "familia": "roformer", "datos": None})
    repo = raiz / "Demucs_Models" / "v3_v4_repo"
    for y in sorted(repo.glob("*.yaml"), key=lambda y: y.stem != "htdemucs") if repo.is_dir() else []:
        firmas = re.findall(r"['\"]([0-9a-f]{8})['\"]", y.read_text(encoding="utf-8").split("weights")[0])
        archivo = next(repo.glob(f"{firmas[0]}-*.th"), None) if len(firmas) == 1 else None
        if archivo:
            lista.append({"id": f"demucs/{y.stem}", "nombre": y.stem, "tarea": "pistas", "ruta": str(archivo), "familia": "demucs", "datos": None})
    return lista


# ---------------------------------------------------------------- trabajos
trabajo, ultimo = {}, {"error": None, "resultados": []}
hechos = {}         # como acabo cada trabajo, por su numero: asi quien lo pidio recibe lo suyo aunque despues haya empezado otro
candado = threading.Lock()
ultima_visita = time.time()


def etapa(texto, hecho=None, total=None):
    if trabajo.get("cancelar"):
        raise Cancelado
    trabajo.update(etapa=texto, hecho=hecho, total=total)


def avance(r):
    etapa(r["texto"], r.get("hecho"), r.get("total"))
    trabajo.update(quedan=r.get("quedan"), muestra=r.get("muestra"), epoca=r.get("epoca"), epocas=r.get("epocas"))


def pasar_por_applio(entrada, salida, a, voz):
    dejar_solo(rvc)
    etapa("Preparando el cambio de voz")
    rvc.pedir("convertir", avance, entrada=str(entrada), salida=str(salida), modelo=voz["modelo"], indice=voz["indice"],
              **{k: v for k, v in a.items() if k not in ("voz", "formantes")})
    if a.get("formantes"):              # despues de convertir: antes no sirve, porque la voz entrenada borra el cambio
        etapa("Ajustando los formantes")
        x, sr = sf.read(str(salida), dtype="float32")
        x = formantes.cambiar(x, sr, 1.18 ** (a["formantes"] / 100))
        sf.write(str(salida), x / max(1.0, float(np.abs(x).max()) / 0.98), sr, subtype="PCM_24")


def limpiar_applio(a):
    if not a:
        return None, None
    voz = voces_applio().get(a.get("voz"))
    if not voz:
        raise Problema("Esa voz ya no está en la carpeta «voces RVC». Elige otra.")
    def num(k, d, lo, hi):
        return min(hi, max(lo, float(a.get(k, d))))
    return {"voz": voz["id"], "ajuste": a.get("ajuste") if a.get("ajuste") in ("grave", "aguda") else "igual",
            "formantes": num("formantes", 0, -100, 100),        # hacia mujer en positivo, hacia hombre en negativo
            "semitonos": int(num("semitonos", 0, -24, 24)), "parecido": num("parecido", .75, 0, 1),
            "proteccion": num("proteccion", .33, 0, .5), "volumen": num("volumen", 1, 0, 1),
            "metodo": a.get("metodo") if a.get("metodo") in ("rmvpe", "fcpe", "crepe") else "rmvpe",
            "limpiar": bool(a.get("limpiar")), "dividir": bool(a.get("dividir")), "autotune": bool(a.get("autotune"))}, voz


EN_INGLES = {"Voz": "Vocals", "Música": "Music", "Batería": "Drums", "Bajo": "Bass", "Resto": "Other", "Voz principal": "Lead vocals", "Coros": "Backing vocals", "Música y coros": "Music and backing vocals", "Guitarra": "Guitar", "Piano": "Piano",
             "Sin eco": "No echo", "Solo eco": "Echo only", "Sin ruido": "No noise", "Solo ruido": "Noise only", "Voces sueltas": "Other voices"}


FUERA_DE_NOMBRE = r"[^\w\s\u0900-\u0963-]"      # las vocales del hindi no cuentan como letra para \w


def nombre_archivo(texto, applio_nombre):
    if AJUSTES["idioma"] != "es" and applio_nombre:
        applio_nombre = EN_INGLES.get(applio_nombre) or applio_nombre.replace(" con música", " with music").replace(" solo voz", " vocals only").replace("Persona ", "Person ")
    limpio = " ".join(re.sub(FUERA_DE_NOMBRE, "", texto).split()[:6])[:48].strip() or "audio"
    limpio += f" - {applio_nombre}" if applio_nombre else ""
    base = f"{datetime.now():%Y-%m-%d %H%M} {re.sub(FUERA_DE_NOMBRE, '', limpio)}"
    n, r = 2, SALIDAS / f"{base}.wav"
    while r.exists():
        r, n = SALIDAS / f"{base} {n}.wav", n + 1
    return r


def modelo_voz():
    m = next((m for m in modelos_uvr() if m["tarea"] == "voz"), None)
    if not m:
        raise Problema("Falta un modelo para separar la voz. Descárgalo desde Ultimate Vocal Remover.")
    return m


def separar_con(m, entrada, carpeta):
    """Pasa un audio por un modelo y devuelve {nombre de la pista: archivo}."""
    carpeta.mkdir(parents=True)
    dejar_solo(uvr)
    etapa("Preparando el separador")
    r = uvr.pedir("separar", avance, entrada=str(entrada), carpeta=str(carpeta), tarea=m["tarea"], ruta=m["ruta"], familia=m["familia"], datos=m["datos"])
    return {p["nombre"]: p["ruta"] for p in r["pistas"]}


def sumar(a, b, destino, ganancia=1.0):
    x, y = leer_estereo(a), leer_estereo(b)
    n = min(len(x), len(y))
    sf.write(str(destino), x[:n] + y[:n] * ganancia, 44100, subtype="FLOAT")
    return destino


def anotar(d):
    """Guarda la ficha de un audio terminado, con lo que se tardo en hacerlo."""
    ahora = time.time()
    d["tardo"] = round(ahora - (trabajo.get("desde") or trabajo["inicio"]), 1)
    trabajo["desde"] = ahora            # si se pidieron varias versiones, cada una cuenta lo suyo
    guardar_json(DATOS / f"{d['id']}.json", d)
    ultimo["resultados"].append(d["id"])


def preparar_pedido(p):
    """Revisa todo antes de empezar, para avisar de los errores enseguida."""
    t = {"tipo": p.get("tipo")}
    if t["tipo"] in FUNCIONES:
        hace_falta(t["tipo"])
    if (p.get("applio") or {}).get("voz"):
        hace_falta("convertir")
    t["applio"], t["voz"] = limpiar_applio(p.get("applio")) if t["tipo"] != "separar" else (None, None)
    if t["tipo"] in ("convertir", "separar"):
        if t["tipo"] == "separar":
            opciones = [m for m in modelos_uvr() if m["tarea"] == p.get("tarea")]
            if not opciones:
                raise Problema("Falta un modelo para eso. Descárgalo desde Ultimate Vocal Remover.")
            t["modelo"] = next((m for m in opciones if m["id"] == p.get("modelo")), opciones[0])
            if p.get("tarea") == "coros":       # primero se aparta toda la voz y despues la principal de los coros
                t["coros"], t["modelo"] = t["modelo"], modelo_voz()
            t["silencios"] = bool(p.get("silencios"))
        elif not t["voz"]:
            raise Problema("Elige la voz a la que quieres pasar el audio.")
        t["musica"] = t["tipo"] == "convertir" and bool(p.get("musica"))
        if t["musica"]:
            # La musica no cambia de tono: la voz solo sigue afinada con ella si se mueve por octavas completas.
            t["applio"].update(semitonos={"grave": -12, "aguda": 12}.get(t["applio"]["ajuste"], 0), ajuste="igual")
            t["modelo"] = modelo_voz()
            t["coros"] = next((m for m in modelos_uvr() if m["tarea"] == "coros"), None) if p.get("coros", True) else None
        if p.get("resultado"):
            d = leer_json(ruta_id(DATOS, p["resultado"], ".json"))
            if t["musica"] and d["tipo"] == "cancion":      # ya esta separada: solo hay que cambiar la voz
                t["separadas"] = ruta_id(DATOS, d["id"], "_previo.wav"), archivo_de(d, 2)
                t["escala"], t["sonoridad"] = float(d.get("escala", 1)), d.get("sonoridad")
                if d.get("coros") and t["coros"]:
                    t["ya_sin_coros"] = True
                elif d.get("coros"):            # ahora los coros tambien cambian: se rehace la cancion original y se empieza de nuevo
                    t["rehacer"], t["separadas"] = t["separadas"], None
            t["entrada"], t["titulo"] = archivo_de(d, p.get("pista"), True), d["titulo"]
        else:
            t["entrada"] = ruta_id(TEMP, p.get("audio") or "", ".wav") if p.get("audio") else None
            if not t["entrada"]:
                raise Problema("Falta el audio. Sube un archivo o graba tu voz.")
            t["titulo"] = str(p.get("nombre") or "Grabación")[:120]
        return t
    if t["tipo"] not in ("inventar", "clonar"):
        raise Problema("Pedido no válido.")
    t["texto"] = str(p.get("texto") or "").strip()
    if not t["texto"]:
        raise Problema("Escribe lo que tiene que decir la voz.")
    if len(t["texto"]) > 20000:
        raise Problema("El texto pasa de 20.000 caracteres. Divídelo en partes.")
    t["titulo"] = t["texto"][:120]
    t["idioma"] = p.get("idioma") if p.get("idioma") in IDIOMAS else "Spanish"
    if t["tipo"] == "inventar":
        t["descripcion"] = str(p.get("descripcion") or "").strip()
        if not t["descripcion"]:
            raise Problema("Describe cómo suena la voz.")
        if len(t["texto"]) > 600 and "clonar" not in funciones_puestas():       # el motor clona el resto de un texto largo a partir del primer trozo
            raise Problema("Para inventar con textos de más de 600 caracteres hace falta tener también Clonar. Acorta el texto, o añade Clonar en Ajustes.")
        t["versiones"] = min(3, max(1, int(p.get("versiones") or 1)))
        return t
    r = p.get("referencia") or {}
    if r.get("voz"):
        c = ruta_id(VOCES, r["voz"], "")
        d = leer_json(c / "datos.json")
        t.update(ref_audio=c / "voz.wav", ref_texto=d.get("texto", ""), origen=d["nombre"])
    elif r.get("audio"):
        origen = ruta_id(TEMP, r["audio"], ".wav")
        ini, fin = max(0.0, float(r.get("inicio") or 0)), float(r.get("fin") or 0)
        if fin - ini < 1:
            raise Problema("El fragmento de muestra es muy corto. Elige al menos 3 segundos.")
        corte = TEMP / f"{nuevo_id()}.wav"
        ffmpeg(origen, corte, "-ss", f"{ini}", "-t", f"{min(fin - ini, 30)}", "-ac", "1", "-ar", "24000")
        t.update(ref_audio=corte, ref_texto=str(r.get("texto") or "").strip(), origen=str(r.get("nombre") or "tu audio")[:60])
    else:
        raise Problema("Falta la voz de muestra. Sube un audio, graba uno o elige una voz guardada.")
    return t


def ejecutar_separar(t):
    id_, m = nuevo_id(), t["modelo"]
    carpeta = TEMP / id_
    if t.get("coros"):
        trabajo["paso"] = [1, 2]
        todo = separar_con(m, t["entrada"], carpeta / "voz")
        trabajo["paso"] = [2, 2]
        m = t["coros"]
        pistas = {**separar_con(m, todo["Voz"], carpeta / "coros"), "Música": todo["Música"]}
    elif m["tarea"] == "personas":
        trabajo["paso"] = [1, 2]
        todo = separar_con(modelo_voz(), t["entrada"], carpeta / "voz")
        con_musica = 20 * np.log10(volumen(leer_estereo(todo["Música"])) / volumen(leer_estereo(todo["Voz"]))) > -32
        trabajo["paso"] = [2, 2]
        dejar_solo(entrenador)
        r = entrenador.pedir("personas", avance, entrada=str(todo["Voz"] if con_musica else t["entrada"]), huellas=str(HUELLAS), carpeta=str(carpeta), silencios=t["silencios"])
        pistas = {p["nombre"]: p["ruta"] for p in r["pistas"]}
        if "Persona 1" not in pistas:
            raise Problema("No encontré una voz clara en ese audio. Prueba con otra grabación.")
        if con_musica and t["silencios"]:       # para montar: con todas las pistas juntas se recupera el audio entero
            pistas["Música"] = todo["Música"]
    else:
        pistas = separar_con(m, t["entrada"], carpeta)
    d = {"id": id_, "tipo": "separar", "titulo": t["titulo"], "creado": time.time(), "tarea": TAREAS[m["tarea"]], "modelo": m["nombre"], "pistas": []}
    for nombre, ruta in pistas.items():
        destino = nombre_archivo(t["titulo"], nombre)
        shutil.move(ruta, destino)
        seg, picos = medir(destino)
        d["pistas"].append({"nombre": nombre, "archivo": destino.name, "segundos": seg, "picos": picos})
    anotar(d)


def leer_estereo(r):
    x, _ = sf.read(str(r), dtype="float32", always_2d=True)
    return x if x.shape[1] == 2 else np.repeat(x[:, :1], 2, axis=1)


def encajar_voz(nueva, original):
    """Deja la voz convertida con el largo, el volumen y el brillo de la original, y en silencio donde nadie canta."""
    n = len(original)
    nueva = np.pad(nueva[:n], ((0, max(0, n - len(nueva))), (0, 0)))
    paso = 2205
    orden = np.abs(original).max(axis=1)
    nivel = np.sqrt(np.add.reduceat(orden ** 2, np.arange(0, n, paso)) / paso) + 1e-9
    db = 20 * np.log10(nivel / nivel.max())
    canta = np.interp(np.arange(n), np.arange(len(db)) * paso + paso / 2, np.clip((db + 55) / 12, 0, 1)).astype(np.float32)
    activo = np.repeat(db > -30, paso)[:n]
    return igualar_voz(nueva * canta[:, None], original, activo)


def mezclar(voz, musica, destino, db=0.0, nivel=1.0):
    """«nivel» devuelve a la musica el volumen que tenia en la cancion original."""
    x = juntar(leer_estereo(voz), leer_estereo(musica), db, nivel)
    tmp = TEMP / f"{nuevo_id()}.wav"
    sf.write(str(tmp), x, 44100)
    for intento in range(12):       # Windows no deja reemplazarlo mientras el reproductor lo lee
        try:
            return shutil.move(tmp, destino)
        except PermissionError:
            if intento == 11:
                raise Problema("La canción se está usando en otro programa. Ciérrala y vuelve a intentarlo.")
            time.sleep(0.25)


def ejecutar_cancion(t):
    id_ = nuevo_id()
    carpeta = TEMP / id_
    carpeta.mkdir()
    sin_coros = t.get("coros") and not t.get("ya_sin_coros")
    pasos = 2 + (not t.get("separadas")) + bool(sin_coros)
    ganancia = t.get("escala", 1)       # la musica guardada pudo bajarse para que la mezcla no se pasara
    if t.get("separadas"):
        voz, musica = t["separadas"]
    else:
        trabajo["paso"] = [1, pasos]
        entrada = sumar(*t["rehacer"], carpeta / "original.wav", ganancia) if t.get("rehacer") else t["entrada"]
        p = separar_con(t["modelo"], entrada, carpeta / "voz")
        voz, musica, ganancia = p["Voz"], p["Música"], 1
    if sin_coros:
        trabajo["paso"] = [pasos - 2, pasos]
        p = separar_con(t["coros"], voz, carpeta / "coros")
        voz, musica, ganancia = p["Voz principal"], sumar(p["Coros"], musica, carpeta / "resto.wav", ganancia), 1
    trabajo["paso"] = [pasos - 1, pasos]
    pasar_por_applio(voz, carpeta / "convertida.wav", t["applio"], t["voz"])
    trabajo["paso"] = [pasos, pasos]
    etapa("Mezclando con la música")
    ffmpeg(carpeta / "convertida.wav", carpeta / "convertida44.wav", "-ac", "2", "-ar", "44100", "-c:a", "pcm_f32le")
    cantada, b = leer_estereo(voz), leer_estereo(musica) * ganancia
    a = encajar_voz(leer_estereo(carpeta / "convertida44.wav"), cantada) * np.float32(10 ** (VOZ_BASE / 20))
    separada = sonoridad(cantada[:len(b)] + b[:len(cantada)])
    objetivo = t.get("sonoridad")       # al probar otra voz se conserva la de la cancion que se subio
    if objetivo is None:
        objetivo = sonoridad(leer_estereo(t["entrada"]) if t.get("entrada") and not t.get("rehacer") and not t.get("separadas") else cantada[:len(b)] + b[:len(cantada)])
    falta = objetivo - separada if None not in (objetivo, separada) else 0       # separar puede bajar un poco toda la cancion
    escala = max(1.0, float(np.abs(a).max()), float(np.abs(b).max()))
    nivel = escala * 10 ** (min(6, max(-6, falta)) / 20)
    nombre = t["voz"]["nombre"]
    d = {"id": id_, "tipo": "cancion", "titulo": t["titulo"], "creado": time.time(), "applio": t["applio"], "applio_nombre": nombre, "volumen_voz": 0,
         "coros": bool(t.get("coros")), "escala": escala, "sonoridad": objetivo, "nivel": nivel, "pistas": []}
    resto = "Música y coros" if t.get("coros") else "Música"
    destinos = [nombre_archivo(t["titulo"], s) for s in (f"{nombre} con música", f"{nombre} solo voz", resto)]
    sf.write(str(destinos[1]), a / escala, 44100)
    sf.write(str(destinos[2]), b / escala, 44100)
    mezclar(destinos[1], destinos[2], destinos[0], 0, nivel)
    shutil.copyfile(voz, DATOS / f"{id_}_previo.wav")
    for etiqueta, r in zip(("Canción completa", f"Voz de {nombre}", resto), destinos):
        seg, picos = medir(r)
        d["pistas"].append({"nombre": etiqueta, "archivo": r.name, "segundos": seg, "picos": picos})
    anotar(d)


def ejecutar(t):
    if t["tipo"] == "separar":
        return ejecutar_separar(t)
    if t.get("musica"):
        return ejecutar_cancion(t)
    versiones = t.get("versiones", 1)
    for v in range(versiones):
        if versiones > 1:
            trabajo["version"] = [v + 1, versiones]
        id_ = nuevo_id()
        d = {"id": id_, "tipo": t["tipo"], "titulo": t["titulo"], "creado": time.time(), "applio": t["applio"],
             "applio_nombre": t["voz"]["nombre"] if t["voz"] else None}
        crudo, final = TEMP / f"{id_}_crudo.wav", TEMP / f"{id_}_final.wav"
        if t["tipo"] == "convertir":
            crudo = t["entrada"]
        else:
            dejar_solo(qwen)
            etapa("Preparando el motor de voz")
            d.update(texto=t["texto"], idioma=t["idioma"])
            ref = DATOS / f"{id_}_ref.wav"
            if t["tipo"] == "inventar":
                r = qwen.pedir("inventar", avance, texto=t["texto"], descripcion=t["descripcion"], idioma=t["idioma"],
                               salida=str(crudo), ref_salida=str(ref))
                d.update(descripcion=t["descripcion"], ref_texto=r["ref_texto"])
            else:
                qwen.pedir("clonar", avance, texto=t["texto"], idioma=t["idioma"], ref_audio=str(t["ref_audio"]),
                           ref_texto=t["ref_texto"], salida=str(crudo))
                shutil.copyfile(t["ref_audio"], ref)
                d.update(origen=t["origen"], ref_texto=t["ref_texto"])
        if t["voz"]:
            pasar_por_applio(crudo, final, t["applio"], t["voz"])
            d["previo"] = f"{id_}_previo.wav"
            shutil.copyfile(crudo, DATOS / d["previo"])
            d["picos_previo"] = medir(crudo)[1]
        else:
            final = crudo
        destino = nombre_archivo(t["titulo"], d["applio_nombre"])
        shutil.copyfile(final, destino)
        d["archivo"] = destino.name
        d["segundos"], d["picos"] = medir(destino)
        anotar(d)


def apuntar_trabajo(**k):
    """Empieza un trabajo nuevo y devuelve su numero."""
    numero = nuevo_id()
    ultimo.update(error=None, resultados=[])
    trabajo.update(id=numero, etapa="Empezando", inicio=time.time(), hecho=None, total=None, **k)
    hechos[numero] = {"listo": False, "cancelado": False, "error": None, "resultados": ultimo["resultados"], "entreno": None}
    while len(hechos) > 300:
        del hechos[next(iter(hechos))]
    return numero


def correr(t, tarea=None):
    mio = hechos[trabajo["id"]]
    try:
        (tarea or ejecutar)(t)
    except Cancelado:
        pass
    except Exception as e:
        if not trabajo.get("cancelar"):
            if not isinstance(e, Problema):
                import traceback
                traceback.print_exc()
            ultimo["error"] = mio["error"] = str(e) if isinstance(e, Problema) else f"Algo falló: {e}"
    finally:
        mio.update(listo=True, cancelado=bool(trabajo.get("cancelar")), entreno=dict(entreno) if trabajo.get("tipo") == "entrenar" else None)
        trabajo.clear()


# ---------------------------------------------------------------- entrenar voces
entreno = {}        # {fase: preparado|listo, ...}: el ultimo audio preparado o la ultima voz creada
HUELLAS = BASE / "modelos/huellas/wespeaker_en_voxceleb_resnet34_LM.onnx"      # para distinguir a las personas que hablan
limpias = []        # los audios del ultimo entrenamiento, ya sin musica ni ruido
if RECUPERADO:
    entreno.update(RECUPERADO["entreno"])
    limpias[:] = RECUPERADO["limpias"]


def recordar_entreno():
    guardar_json(ESTADO_ENTRENO, {"entreno": entreno, "limpias": [str(f) for f in limpias]})


def volumen(x):
    return float(np.sqrt((x ** 2).mean())) + 1e-9


def limpiar_audio(entrada, carpeta, hechos):
    """Prueba cada limpieza y solo se queda con las que de verdad quitan algo; un audio limpio no se toca."""
    actual = entrada
    for tarea, buena, resto, sobra, aviso in (("voz", "Voz", "Música", -32, "la música o los sonidos de fondo"), ("eco", "Sin eco", "Solo eco", -26, "el eco"),
                                              ("ruido", "Sin ruido", "Solo ruido", None, "el siseo")):
        m = next((m for m in modelos_uvr() if m["tarea"] == tarea), None)
        if not m:
            continue
        if tarea == "ruido":        # se mira si los silencios son de verdad silencio
            x = leer_estereo(actual)[:, 0]
            n = len(x) // 882
            db = 20 * np.log10(np.sqrt((x[:n * 882].reshape(n, 882) ** 2).mean(1)) + 1e-7)
            if np.percentile(db, 95) - np.percentile(db, 3) > 48:
                continue
        destino = carpeta / tarea
        destino.mkdir(exist_ok=True)
        r = uvr.pedir("separar", avance, entrada=str(actual), carpeta=str(destino), tarea=tarea, ruta=m["ruta"], familia=m["familia"], datos=m["datos"])
        p = {x["nombre"]: x["ruta"] for x in r["pistas"]}
        if sobra is None or 20 * np.log10(volumen(leer_estereo(p[resto])) / volumen(leer_estereo(p[buena]))) > sobra:
            actual = p[buena]
            hechos.add(aviso)
    return actual


def preparar_entreno(t):
    shutil.rmtree(CARPETA_ENTRENO, ignore_errors=True)
    CARPETA_ENTRENO.mkdir(parents=True, exist_ok=True)
    hechos, entradas = set(), []
    if t["limpiar"]:
        dejar_solo(uvr)
    for i, a in enumerate(t["audios"]):
        if len(t["audios"]) > 1:
            trabajo["audio"] = [i + 1, len(t["audios"])]
        c = CARPETA_ENTRENO / f"a{i}"
        c.mkdir()
        etapa("Escuchando el audio")
        entradas.append(str(limpiar_audio(a, c, hechos) if t["limpiar"] else a))
    trabajo.pop("audio", None)
    dejar_solo(entrenador)
    limpias[:] = entradas
    r = juntar_voz(t["solo"], None, avance)
    entreno.clear()
    entreno.update(fase="preparado", id=nuevo_id(), quitado=sorted(hechos), audios=t["ids"], lista=t["lista"], limpiar=t["limpiar"], solo=t["solo"], **r)
    recordar_entreno()


def juntar_voz(solo, elegidas, al_avanzar, cortes=None):
    nuevo = CARPETA_ENTRENO / f"limpio_{nuevo_id()}.wav"      # nombre nuevo cada vez: el anterior puede estar sonando
    r = entrenador.pedir("preparar", al_avanzar, entradas=limpias, salida=str(nuevo), huellas=str(HUELLAS) if solo and HUELLAS.is_file() else None,
                         carpeta=str(CARPETA_ENTRENO), elegidas=elegidas, cortes=cortes)
    if r["util"] < 20:
        raise Problema(f"Solo quedaron {r['util']:.0f} segundos de voz clara. Hacen falta al menos 30, y mejor varios minutos.")
    return {**r, "archivo": nuevo.name}


AUDIO_DE_VOZ = "audio de entrenamiento.flac"      # va junto a la voz, ya limpio y recortado, para poder entrenar otra vez con el


def ejecutar_entreno(t):
    for m in MOTORES:       # es largo: se cierran del todo para dejar libre tambien la memoria normal
        if m is not entrenador:
            m.matar()
    etapa("Cargando el entrenador")
    carpeta = CARPETA_ENTRENO / "voz"
    shutil.rmtree(carpeta, ignore_errors=True)
    (CARPETA_ENTRENO / "muestra.wav").unlink(missing_ok=True)
    r = entrenador.pedir("entrenar", avance, audio=str(CARPETA_ENTRENO / entreno["archivo"]), carpeta=str(carpeta), nombre=t["nombre"],
                         muestra=str(CARPETA_ENTRENO / "muestra.wav"), calidad=t["calidad"], banda=entreno["banda"])
    destino, n = VOCES_RVC / r["nombre"], 2
    while destino.exists():
        destino, n = VOCES_RVC / f"{r['nombre']} {n}", n + 1
    shutil.move(carpeta, destino)
    try:
        x, sr = sf.read(str(CARPETA_ENTRENO / entreno["archivo"]), dtype="int16")
        sf.write(str(destino / AUDIO_DE_VOZ), x, sr, format="FLAC", subtype="PCM_16")
    except (OSError, RuntimeError) as e:            # la voz ya esta: que falle esto no la estropea
        (destino / AUDIO_DE_VOZ).unlink(missing_ok=True)
        print("No pude guardar el audio de la voz:", e)
    voz = next(v for v in voces_applio().values() if Path(v["modelo"]).parent == destino)
    entreno.update(fase="listo", id=nuevo_id(), voz=voz["id"], nombre=voz["nombre"], pasos=r["pasos"], epoca=r["epoca"], epocas=r["epocas"], tardo=round(time.time() - trabajo["inicio"], 1))
    ESTADO_ENTRENO.unlink(missing_ok=True)
    entrenador.liberar()


# ---------------------------------------------------------------- servidor web
app = FastAPI(docs_url=None, redoc_url=None, openapi_url=None)
PERMITIDOS = {f"127.0.0.1:{PUERTO}", f"localhost:{PUERTO}"}


@app.middleware("http")
async def solo_esta_pc(req: Request, sigue):
    """Impide que una pagina de internet abierta en el navegador le de ordenes a Voxforma."""
    origen = req.headers.get("origin")
    if req.headers.get("host") not in PERMITIDOS or (origen and origen.split("://")[-1] not in PERMITIDOS):
        return JSONResponse({"error": "No permitido"}, 403)
    r = await sigue(req)
    if not req.url.path.startswith("/fuentes"):
        r.headers["Cache-Control"] = "no-cache"
    return r


@app.exception_handler(Problema)
async def con_problema(_, e):
    return JSONResponse({"error": str(e)}, 400)


otro = {"visto": 0.0, "si": False}


def otro_servidor():
    """El servidor suelto de Qwen (puerto 7861) ocupa la misma tarjeta si tiene un modelo cargado."""
    if time.time() - otro["visto"] > 15:
        otro["visto"], otro["si"] = time.time(), False
        if ocupado(7861):
            try:
                with urllib.request.urlopen("http://127.0.0.1:7861/estado", timeout=1) as r:
                    otro["si"] = bool(json.load(r).get("modo"))
            except Exception:
                pass
    return otro["si"]


def version_web():
    return str(max(f.stat().st_mtime_ns for f in (BASE / "web").rglob("*.*")))


def enlace_apoyo():
    """El enlace para donar se pone en config.json («apoyo»). Solo vale si lleva a una pagina de donaciones conocida."""
    try:
        e = str(json.loads((BASE / "config.json").read_text(encoding="utf-8-sig")).get("apoyo") or "").strip()
    except (OSError, ValueError):
        return ""
    return e if re.fullmatch(r"https://((www\.)?paypal\.me/|(www\.)?paypal\.com/(paypalme/|ncp/payment/|donate/?\?)|ko-fi\.com/|github\.com/sponsors/)[\w.~/?=&%-]+", e) else ""


@app.get("/")
def portada():
    """La pagina sale ya con el idioma y el tema elegidos, para que no parpadee al abrir."""
    datos = json.dumps(AJUSTES, ensure_ascii=False).replace("<", "\\u003c")
    s = (BASE / "web" / "index.html").read_text(encoding="utf-8")
    s = s.replace('<html lang="es">', f'<html lang="{AJUSTES["idioma"]}">').replace("/*AJUSTES*/{}", datos).replace('/*APOYO*/""', json.dumps(enlace_apoyo())).replace('/*FUNCIONES*/["inventar", "clonar", "convertir", "separar", "entrenar"]', json.dumps(funciones_puestas()))
    if AJUSTES["idioma"] not in ("es", "en"):
        s = s.replace("<!--IDIOMA-->", f'<script src="idiomas/{AJUSTES["idioma"]}.js?v={version_web()}"></script>')
    s = s.replace('/*VERSION*/""', json.dumps(version_web()))
    return HTMLResponse(re.sub(r'(src|href)="(\w+\.(?:js|css))"', rf'\1="\2?v={version_web()}"', s))


@app.post("/api/ajustes")
def cambiar_ajustes(p: dict):
    if p.get("fondo") in OPCIONES["fondo"] and p["fondo"] != AJUSTES["fondo"]:
        arrancar_con_windows(p["fondo"])
    for k, v in p.items():
        if k in OPCIONES and v in OPCIONES[k]:
            AJUSTES[k] = next(o for o in OPCIONES[k] if o == v)      # 30.0 se guarda como 30
    tmp = ARCHIVO_AJUSTES.with_suffix(".tmp")
    tmp.write_text(json.dumps(AJUSTES, indent=1), encoding="utf-8")
    reemplazar(tmp, ARCHIVO_AJUSTES)
    if "idioma" in p:
        poner_idioma_archivos()
    return AJUSTES


@app.get("/api/ajustes")
def ver_ajustes():
    return AJUSTES


@app.post("/api/cerrar")
def cerrar():
    if trabajo:
        raise Problema("Voxforma está trabajando. Espera a que termine o cancélalo.")

    def adios():
        time.sleep(1)
        for m in MOTORES:
            m.matar()
        os._exit(0)
    threading.Thread(target=adios, daemon=True).start()
    return {"ok": True}


@app.post("/api/soltar-gpu")
def soltar_gpu():
    if trabajo:
        raise Problema("Voxforma está trabajando. Espera a que termine o cancélalo.")
    for m in MOTORES:
        m.matar()
    return {"ok": True}


@app.post("/api/recargar")
def recargar_todo():
    """Vuelve a mirar voces y modelos; si el programa se actualizo mientras estaba abierto, lo reinicia."""
    huellas.clear()
    otro["visto"] = 0.0
    if not trabajo and not descarga.get("activa") and str(Path(__file__).stat().st_mtime_ns) != VERSION:
        subprocess.Popen([sys.executable, str(Path(__file__)), "--sin-ventana"], creationflags=SIN_VENTANA, cwd=str(BASE))
        return {"reinicia": True}
    return {"reinicia": False}


@app.get("/api/funciones")
def ver_funciones():
    """Las cinco funciones, si estan instaladas y cuanto espacio devuelve quitar cada una."""
    hay = funciones_puestas()
    return [{"id": f, "instalada": f in hay, "libera": libera(BASE, f) if PROPIO and f in hay else 0, "descarga": 0 if f in hay else descarga_de(BASE, f)} for f in FUNCIONES]


@app.delete("/api/funciones/{f}")
def quitar_funcion(f: str):
    with candado:
        hay = funciones_puestas()
        if trabajo:
            raise Problema("Voxforma está trabajando. Espera a que termine o cancélalo.")
        if not PROPIO or f not in hay:
            raise Problema("Esa función no está instalada.")
        if descarga.get("activa"):
            raise Problema("Espera a que termine la descarga, o cancélala.")
        if len(hay) == 1:
            raise Problema("Es la única función que queda. Para quitar Voxforma entero, ciérralo y borra su carpeta.")
        quedan = [x for x in hay if x != f]
        antes = libera(BASE, f)
        for m in MOTORES:       # pueden tener el modelo abierto
            m.matar()
        espera = pendiente(BASE)
        guardar_quitadas(BASE, set(FUNCIONES) - set(quedan), espera)
        mal = borrar_sobrantes(BASE, [*quedan, espera])
        huellas.clear()
    if mal:
        raise Problema("La función ya no está, pero Windows no dejó borrar todos sus archivos. Se borrarán la próxima vez que abras Voxforma.")
    return {"liberado": antes, "funciones": quedan}


descarga = {}       # la funcion que se esta anadiendo: {funcion, activa, hecho, total, error}


def ver_descarga():
    """Como va, o la que quedo a medias la ultima vez."""
    if descarga:
        return {k: descarga[k] for k in ("funcion", "activa", "hecho", "total", "error")}
    f = pendiente(BASE) if PROPIO else None
    return {"funcion": f, "activa": False, "hecho": 0, "total": 0, "error": None} if f else None


@app.post("/api/funciones/{f}")
def anadir_funcion(f: str):
    """Descarga los modelos que le faltan a esa funcion, sin parar lo demas. Si se corta, al repetirlo sigue donde iba."""
    from motores import instalar
    with candado:
        if f not in FUNCIONES or f in funciones_puestas():
            raise Problema("Esa función ya está instalada.")
        if descarga.get("activa"):
            raise Problema("Espera a que termine la descarga, o cancélala.")
        otra = pendiente(BASE)
        fuera = set(FUNCIONES) - set(funciones_puestas())
        guardar_quitadas(BASE, fuera, f)
        if otra and otra != f:
            borrar_sobrantes(BASE, set(FUNCIONES) - fuera | {f})
        instalar.ES = AJUSTES["idioma"] == "es"
        obra = instalar.Instalacion(BASE, [f], lambda **k: descarga.update({c: k[c] for c in ("hecho", "total") if c in k}))
        descarga.clear()
        descarga.update(funcion=f, activa=True, hecho=0, total=0, error=None, obra=obra)

    def bajar():
        try:
            instalar.despierto(True)
            obra.solo_modelos(f)
            with candado:
                guardar_quitadas(BASE, quitadas(BASE) - {f})
                huellas.clear()
                descarga.clear()
        except instalar.Parado:
            with candado:
                guardar_quitadas(BASE, quitadas(BASE))
                borrar_sobrantes(BASE, funciones_puestas())
                descarga.clear()
        except Exception as e:
            print("Al añadir una funcion:", repr(e))
            descarga.update(activa=False, error=str(e) if isinstance(e, instalar.Fallo) else f"Algo falló: {e}")
        finally:
            instalar.despierto(False)
    threading.Thread(target=bajar, daemon=True).start()
    return {"ok": True}


@app.post("/api/cancelar-descarga")
def cancelar_descarga():
    """Para la descarga y borra lo que se habia bajado."""
    if descarga.get("activa"):
        descarga["obra"].parar.set()
    else:
        with candado:
            descarga.clear()
            guardar_quitadas(BASE, quitadas(BASE))
            borrar_sobrantes(BASE, funciones_puestas())
    return {"ok": True}


@app.get("/api/estado")
def estado():
    global ultima_visita
    ultima_visita = time.time()
    t = dict(trabajo)
    if t:
        t["segundos"] = int(time.time() - t["inicio"])
        t.pop("cancelar", None)
    return {"trabajo": t or None, "error": ultimo["error"], "resultados": ultimo["resultados"], "otro_servidor": otro_servidor(),
            "faltan": [m.nombre for m in (qwen, rvc) if not m.python], "funciones": funciones_puestas(), "descarga": ver_descarga(), "version": VERSION, "entreno": entreno or None, "huellas": HUELLAS.is_file(), "oido": (BASE / OIDO).is_file(), "web": version_web()}


@app.get("/api/trabajo/{numero}")
def ver_trabajo(numero: str):
    """Como va, o como acabo, un trabajo concreto."""
    d = hechos.get(numero)
    if not d:
        raise Problema("Voxforma se reinició y ese trabajo ya no está.")
    actual = estado()["trabajo"] if not d["listo"] else None
    return {**d, "resultados": list(d["resultados"]), "trabajo": actual if actual and actual.get("id") == numero else None}


def audio_de_voz(v):
    r = Path(v["modelo"]).parent / AUDIO_DE_VOZ
    return r if r.is_file() else None


@app.post("/api/reusar-audio")
def reusar_audio(p: dict):
    """Pone otra vez, como si se acabara de subir, el audio con el que se entreno una voz."""
    v = voces_applio().get(str(p.get("voz")))
    origen = v and audio_de_voz(v)
    if not origen:
        raise Problema("Esa voz no tiene guardado el audio con el que se entrenó.")
    id_ = nuevo_id()
    ffmpeg(origen, TEMP / f"{id_}.wav", "-ar", "44100")
    seg, picos = medir(TEMP / f"{id_}.wav", 300)
    return {"id": id_, "segundos": seg, "picos": picos, "nombre": v["nombre"], "para": re.sub(r"[_ ]?\d+e( \d+)?$", "", origen.parent.name) or origen.parent.name}


@app.get("/api/applio")
def listar_applio():
    return [{"id": v["id"], "nombre": v["nombre"], "con_indice": bool(v["indice"]), "audio": bool(audio_de_voz(v))} for v in voces_applio().values()]


def es_voz_rvc(f):
    """Mira la ficha interna del .pth sin ejecutarla: las voces listas para usar llevan 'weight', 'config' y 'emb_g'."""
    f.seek(0)
    try:
        with zipfile.ZipFile(f) as z:
            ficha = z.read(next(n for n in z.namelist() if n.endswith("data.pkl")))
    except (zipfile.BadZipFile, StopIteration):
        f.seek(0)
        ficha = f.read(3_000_000)
    return all(k in ficha for k in (b"config", b"weight", b"emb_g"))


@app.post("/api/voces-rvc")
def anadir_voz(archivos: list[UploadFile]):
    """Guarda una voz descargada: un .zip, o el .pth con su .index."""
    lote = TEMP / nuevo_id()
    lote.mkdir()
    piezas, nombre = [], ""
    try:
        for a in archivos:
            origen = Path((a.filename or "").replace("\\", "/"))
            if origen.suffix.lower() == ".zip":
                nombre = nombre or origen.stem
                try:
                    with zipfile.ZipFile(a.file) as z:
                        for i in z.infolist():
                            n = Path(i.filename.replace("\\", "/")).name
                            if Path(n).suffix.lower() in (".pth", ".index") and not n.startswith("._"):
                                with z.open(i) as e, open(lote / n, "wb") as s:
                                    shutil.copyfileobj(e, s, 1 << 20)
                                piezas.append(lote / n)
                except (zipfile.BadZipFile, RuntimeError):
                    raise Problema("No pude abrir ese .zip: está dañado o tiene contraseña.")
            elif origen.suffix.lower() in (".pth", ".index"):
                with open(lote / origen.name, "wb") as s:
                    shutil.copyfileobj(a.file, s, 1 << 20)
                piezas.append(lote / origen.name)
        buenas = []
        for p in piezas:
            if p.suffix.lower() == ".pth" and not re.match(r"[GD]_", p.name):
                with open(p, "rb") as f:
                    if es_voz_rvc(f):
                        buenas.append(p)
        if not buenas:
            raise Problema("Ahí no hay ninguna voz RVC. Necesito el archivo .pth de la voz, o el .zip que lo trae.")
        nombre = buenas[0].stem if not nombre or buenas[0].stem.lower() != "model" and len(buenas) == 1 else nombre
        nombre = re.sub(r'[<>:"/\\|?*\x00-\x1f]', "", nombre).strip(" .")[:80] or "Voz nueva"
        destino, n = VOCES_RVC / nombre, 2
        while destino.exists():
            destino, n = VOCES_RVC / f"{nombre} {n}", n + 1
        destino.mkdir(parents=True)
        for p in buenas + [p for p in piezas if p.suffix.lower() == ".index"]:
            shutil.move(p, destino / p.name)
        return {"voces": [v["id"] for v in voces_applio().values() if Path(v["modelo"]).parent == destino]}
    finally:
        shutil.rmtree(lote, ignore_errors=True)


@app.get("/api/separadores")
def separadores():
    return [{k: m[k] for k in ("id", "nombre", "tarea")} for m in modelos_uvr()]


@app.post("/api/usar")
def usar(p: dict):
    """Toma un audio ya generado (o una de sus pistas) como punto de partida para otra cosa."""
    d = leer_json(ruta_id(DATOS, p.get("resultado"), ".json"))
    r = archivo_de(d, p.get("pista"))
    id_ = nuevo_id()
    shutil.copyfile(r, TEMP / f"{id_}.wav")
    seg, picos = medir(r, 300)
    return {"id": id_, "segundos": seg, "picos": picos, "nombre": d["titulo"][:60]}


@app.post("/api/audio")
def subir(archivo: UploadFile):
    id_ = nuevo_id()
    bruto = TEMP / f"{id_}.subido"
    with open(bruto, "wb") as f:
        shutil.copyfileobj(archivo.file, f)
    try:
        ffmpeg(bruto, TEMP / f"{id_}.wav", "-ac", "2", "-ar", "44100")
    finally:
        bruto.unlink(missing_ok=True)
    seg, picos = medir(TEMP / f"{id_}.wav", 300)
    if seg < 0.5:
        raise Problema("El audio está vacío o dura menos de medio segundo.")
    return {"id": id_, "segundos": seg, "picos": picos, "nombre": Path(archivo.filename or "Grabación").stem.replace("_", " ")}


@app.get("/api/audio/{id_}")
def oir_subido(id_: str):
    return FileResponse(ruta_id(TEMP, id_, ".wav"))


@app.post("/api/generar")
def generar(p: dict):
    with candado:
        if trabajo:
            raise Problema("Ya hay un audio en marcha. Espera a que termine o cancélalo.")
        t = preparar_pedido(p)
        numero = apuntar_trabajo(tipo=t["tipo"])
    threading.Thread(target=correr, args=(t,), daemon=True).start()
    return {"ok": True, "trabajo": numero}


def empezar(t, tarea, tipo="entrenar"):
    if trabajo:
        raise Problema("Ya hay algo en marcha. Espera a que termine o cancélalo.")
    numero = apuntar_trabajo(tipo=tipo)
    threading.Thread(target=correr, args=(t, tarea), daemon=True).start()
    return {"ok": True, "trabajo": numero}


@app.post("/api/preparar-voz")
def preparar_voz(p: dict):
    lista = [{"id": str(a.get("id")), "nombre": str(a.get("nombre") or "Audio")[:120], "segundos": float(a.get("segundos") or 0)}
             for a in p.get("audios") or [] if isinstance(a, dict)][:200]
    ids = [a["id"] for a in lista]
    if not ids:
        raise Problema("Añade al menos un audio de la voz.")
    hace_falta("entrenar")
    with candado:
        return empezar({"audios": [ruta_id(TEMP, a, ".wav") for a in ids], "ids": ids, "lista": lista, "limpiar": bool(p.get("limpiar", True)), "solo": bool(p.get("solo", True))}, preparar_entreno)


@app.post("/api/elegir-voces")
def elegir_voces(p: dict):
    """Cambia con que voces del audio se entrena. No repite la limpieza, asi que es cosa de un momento."""
    elegidas = sorted({v for v in p.get("voces") or [] if isinstance(v, int) and 0 <= v < len(entreno.get("voces") or [])})
    if entreno.get("fase") != "preparado" or not elegidas:
        raise Problema("Elige al menos una voz.")
    with candado:
        if p.get("entreno") and p["entreno"] != entreno.get("id"):
            raise Problema("Mientras tanto se preparó otro audio para entrenar. Vuelve a preparar el tuyo.")
        if trabajo:
            raise Problema("Ya hay algo en marcha. Espera a que termine o cancélalo.")
        entreno.update(juntar_voz(True, elegidas, lambda r: None, cortes_de_voces()), id=nuevo_id())
        recordar_entreno()
    return entreno


def cortes_de_voces():
    return {n: v["cortes"] for n, v in enumerate(entreno.get("voces") or []) if v.get("cortes")}


def trozos_validos(p, dura):
    """Los trozos que hay que quitar, en segundos: ordenados, sin salirse del audio y juntando los que se pisan."""
    lista = []
    for c in p.get("cortes") or []:
        try:
            a, b = max(0.0, float(c[0])), min(dura, float(c[1]))
        except (TypeError, ValueError, IndexError, KeyError):
            raise Problema("Esos trozos no son válidos.")
        if b - a >= 0.02:
            lista.append([round(a, 3), round(b, 3)])
    juntos = []
    for a, b in sorted(lista):
        if juntos and a <= juntos[-1][1]:
            juntos[-1][1] = max(b, juntos[-1][1])
        else:
            juntos.append([a, b])
    return juntos


def pista_entera(d, n):
    """El audio de una pista antes de cortarle nada."""
    r = DATOS / f"{d['id']}_{n}_entera.wav"
    return r if r.is_file() else archivo_de(d, n)


def pista_separada(p):
    ficha = ruta_id(DATOS, p.get("resultado"), ".json")
    d, n = leer_json(ficha), p.get("pista")
    if d.get("tipo") != "separar" or not isinstance(n, int) or not 0 <= n < len(d["pistas"]):
        raise Problema("Solo se pueden cortar las pistas de Separar.")
    return ficha, d, n


@app.post("/api/cortar")
def cortar(p: dict):
    """Quita trozos de una pista separada o de una voz del audio para entrenar. Siempre se parte del original, asi que se pueden recuperar."""
    with candado:
        if trabajo:
            raise Problema("Ya hay algo en marcha. Espera a que termine o cancélalo.")
        if "voz" in p:
            voces, v = entreno.get("voces") or [], p["voz"]
            if entreno.get("fase") != "preparado" or not isinstance(v, int) or not 0 <= v < len(voces):
                raise Problema("Primero prepara el audio.")
            cortes = {**cortes_de_voces(), v: trozos_validos(p, sf.info(str(CARPETA_ENTRENO / f"voz{v}.wav")).duration)}
            entreno.update(juntar_voz(entreno["solo"], [n for n, x in enumerate(voces) if x["usada"]], lambda r: None, cortes), id=nuevo_id())
            recordar_entreno()
            return entreno
        ficha, d, n = pista_separada(p)
        return rehacer_pista(ficha, d, n, trozos_validos(p, sf.info(str(pista_entera(d, n))).duration), bool(p.get("silencio")), d["pistas"][n].get("volumen", 0))


@app.post("/api/volumen-pista")
def volumen_pista(p: dict):
    """Sube o baja una pista de Separar. Se parte siempre de la original, asi que cambiarlo muchas veces no la estropea."""
    with candado:
        if trabajo:
            raise Problema("Ya hay algo en marcha. Espera a que termine o cancélalo.")
        ficha, d, n = pista_separada(p)
        e = d["pistas"][n].get("edicion") or {}
        return rehacer_pista(ficha, d, n, e.get("cortes") or [], bool(e.get("silencio")), round(min(12.0, max(-12.0, float(p.get("volumen") or 0))), 1))


def rehacer_pista(ficha, d, n, cortes, silencio, db):
    """Vuelve a escribir una pista desde la original, con sus cortes y su volumen."""
    origen, pista = pista_entera(d, n), d["pistas"][n]
    destino, guardada = SALIDAS / pista["archivo"], DATOS / f"{d['id']}_{n}_entera.wav"
    x, sr = sf.read(str(origen), dtype="float32", always_2d=True)
    quedan, i = [], 0
    for a, b in [*cortes, [len(x) / sr, 0]]:
        a = min(len(x), round(a * sr))
        if a > i:
            quedan.append((i, a))
        i = round(b * sr)
    if sum(b - a for a, b in quedan) < sr * 0.2:
        raise Problema("Así no quedaría nada en esa pista. Deja al menos un trozo.")
    tmp = destino.with_suffix(".parcial")
    if cortes or db:
        partes, y = [], np.zeros_like(x)
        for a, b in quedan:
            t = x[a:b].copy()
            k = min(len(t) // 2, sr // 125)              # entradas y salidas suaves, para que no se oiga un chasquido
            rampa = np.linspace(0, 1, k, dtype=np.float32)[:, None]
            if a:
                t[:k] *= rampa
            if b < len(x):
                t[len(t) - k:] *= rampa[::-1]
            y[a:b] = t
            partes.append(t)
        if not guardada.is_file():
            shutil.copyfile(origen, guardada)
        y = y if silencio or not cortes else np.concatenate(partes)
        if db:
            y = limitar(y * np.float32(10 ** (db / 20)))        # si un pico se pasa, se baja solo ese instante
        sf.write(str(tmp), y, sr, format="WAV", subtype=sf.info(str(origen)).subtype)
        reemplazar(tmp, destino)
    elif guardada.is_file():
        shutil.copyfile(guardada, tmp)
        reemplazar(tmp, destino)
        quitar(guardada)
    pista["segundos"], pista["picos"] = medir(destino)
    pista["v"], pista["volumen"] = nuevo_id(), db
    pista.pop("edicion", None)
    if cortes:
        pista["edicion"] = {"cortes": cortes, "silencio": silencio, "entera": round(len(x) / sr, 2)}
    guardar_json(ficha, d)
    (TEMP / f"{d['id']}_{n}.mp3").unlink(missing_ok=True)
    return {**pista, "n": n}


# ---------------------------------------------------------------- escribir lo que dice un audio
OIDO = "modelos/oido/whisper-large-v3-turbo.safetensors"


def ejecutar_escuchar(t):
    if not (BASE / OIDO).is_file():
        from motores import instalar
        instalar.ES = AJUSTES["idioma"] == "es"
        def bajando(**k):
            etapa("Descargando el modelo que escucha (solo la primera vez)", k.get("hecho", 0) >> 20, k.get("total", 0) >> 20)
        try:
            instalar.Instalacion(BASE, [], bajando).solo_modelos(uno=OIDO)
        except instalar.Fallo as e:
            raise Problema(str(e))
    etapa("Preparando el audio")
    corte = TEMP / f"{nuevo_id()}.wav"
    ffmpeg(t["origen"], corte, "-ss", f"{t['inicio']}", "-t", f"{t['dura']}", "-ac", "1", "-ar", "16000")
    dejar_solo(qwen)
    texto = qwen.pedir("escuchar", avance, audio=str(corte), red=str(BASE / OIDO))["texto"]
    corte.unlink(missing_ok=True)
    if not texto:
        raise Problema("No se entiende lo que dice ese trozo. Prueba con una parte más clara, o escríbelo tú.")
    hechos[trabajo["id"]]["texto"] = texto


@app.post("/api/escuchar")
def escuchar(p: dict):
    """Escribe lo que se dice en un fragmento de un audio subido (como mucho 30 segundos)."""
    hace_falta("clonar")
    origen = ruta_id(TEMP, p.get("audio") or "", ".wav")
    inicio = max(0.0, float(p.get("inicio") or 0))
    dura = min(30.0, float(p.get("fin") or inicio + 30) - inicio)
    if dura < 0.5:
        raise Problema("Ese fragmento es demasiado corto.")
    with candado:
        return empezar({"origen": origen, "inicio": inicio, "dura": dura}, ejecutar_escuchar, "escuchar")


@app.get("/api/onda")
def onda(resultado: str = "", pista: int = 0, voz: int = -1):
    """El dibujo detallado de un audio para el editor: 40 puntos por segundo, de 0 a 255."""
    if voz >= 0:
        r = CARPETA_ENTRENO / f"voz{voz}.wav"
        if not r.is_file():
            raise Problema("Todavía no hay nada que escuchar.")
    else:
        _, d, n = pista_separada({"resultado": resultado, "pista": pista})
        r = pista_entera(d, n)
    with sf.SoundFile(str(r)) as f:
        paso, dura, picos = max(1, f.samplerate // 40), len(f) / f.samplerate, []
        for b in f.blocks(paso * 4000, dtype="float32", always_2d=True):
            b = np.abs(b).max(1)
            picos.append(np.maximum.reduceat(b, np.arange(0, len(b), paso)))
        por_segundo = f.samplerate / paso
    p = np.concatenate(picos) if picos else np.zeros(1)
    return {"segundos": dura, "por_segundo": por_segundo, "picos": np.rint(p / max(float(p.max()), 1e-4) * 255).astype(int).tolist()}


@app.post("/api/entrenar")
def entrenar(p: dict):
    nombre = re.sub(r'[<>:"/\\|?*\x00-\x1f]', "", str(p.get("nombre") or "")).strip(" .")[:60]
    if not nombre:
        raise Problema("Ponle un nombre a la voz.")
    hace_falta("entrenar")
    if entreno.get("fase") != "preparado" or not (CARPETA_ENTRENO / entreno["archivo"]).is_file():
        raise Problema("Primero prepara el audio.")
    with candado:
        if p.get("entreno") and p["entreno"] != entreno.get("id"):
            raise Problema("Mientras tanto se preparó otro audio para entrenar. Vuelve a preparar el tuyo.")
        return empezar({"nombre": nombre, "calidad": p.get("calidad")}, ejecutar_entreno)


@app.post("/api/terminar")
def terminar():
    if trabajo.get("tipo") == "entrenar":
        entrenador.mandar("terminar")
    return {"ok": True}


@app.get("/api/entreno/{cual}")
def oir_entreno(cual: str):
    r = CARPETA_ENTRENO / {"limpio": entreno.get("archivo", "-"), "muestra": "muestra.wav"}.get(cual, f"{cual}.wav" if re.fullmatch(r"voz\d{1,2}", cual) else "-")
    if not r.is_file():
        raise Problema("Todavía no hay nada que escuchar.")
    return FileResponse(r)


@app.post("/api/cancelar")
def cancelar(numero: str = ""):
    if trabajo and numero in ("", trabajo.get("id")):       # con numero, solo si es ese: no para el trabajo de otro
        trabajo["cancelar"] = True
        for m in MOTORES:
            m.matar()
    return {"ok": True}


@app.get("/api/resultados")
def resultados():
    lista = []
    for r in sorted(DATOS.glob("*.json"), reverse=True)[:200]:
        try:
            d = leer_json(r)
        except ValueError:
            continue
        if "pistas" in d:
            d["pistas"] = [{**p, "n": n} for n, p in enumerate(d["pistas"]) if (SALIDAS / p["archivo"]).is_file()]
        if d["pistas"] if "pistas" in d else (SALIDAS / d["archivo"]).is_file():
            lista.append(d)
    return lista


def archivo_de(d, pista=None, previo=False):
    if "pistas" in d:
        n = pista if isinstance(pista, int) and 0 <= pista < len(d["pistas"]) else 0
        r = SALIDAS / d["pistas"][n]["archivo"]
    else:
        r = DATOS / d["previo"] if previo and d.get("previo") else SALIDAS / d["archivo"]
    if not r.is_file():
        raise Problema("Ese audio ya no está en la carpeta. Recarga la lista.")
    return r


@app.get("/api/resultados/{id_}/audio")
def oir(id_: str, previo: int = 0, formato: str = "", pista: int = 0, entera: int = 0):
    d = leer_json(ruta_id(DATOS, id_, ".json"))
    r = pista_entera(d, pista) if entera else archivo_de(d, pista, previo)
    if formato == "mp3":
        mp3 = TEMP / f"{id_}{'_previo' if previo else ''}_{pista}.mp3"
        if not mp3.is_file():
            ffmpeg(r, mp3, "-b:a", "256k")
        return FileResponse(mp3, filename=(Path(d["archivo"]).stem if previo else r.stem) + ".mp3")
    return FileResponse(r, filename=(d["archivo"] if previo else r.name) if formato else None)


@app.post("/api/remezclar")
def remezclar(p: dict):
    ficha = ruta_id(DATOS, p.get("resultado"), ".json")
    d = leer_json(ficha)
    if d["tipo"] != "cancion":
        raise Problema("Ese audio no tiene música para mezclar.")
    db = min(12.0, max(-12.0, float(p.get("volumen") or 0)))
    destino = SALIDAS / d["pistas"][0]["archivo"]
    mezclar(archivo_de(d, 1), archivo_de(d, 2), destino, db, d.get("nivel", d.get("escala", 1)))       # las canciones de antes no llevan nivel
    d["volumen_voz"] = db
    d["pistas"][0]["segundos"], d["pistas"][0]["picos"] = medir(destino)
    guardar_json(ficha, d)
    (TEMP / f"{d['id']}_0.mp3").unlink(missing_ok=True)
    return d["pistas"][0]


@app.delete("/api/resultados/{id_}")
def borrar_resultado(id_: str):
    d = leer_json(ruta_id(DATOS, id_, ".json"))
    for a in [p["archivo"] for p in d["pistas"]] if "pistas" in d else [d["archivo"]]:
        quitar(SALIDAS / a)
    for f in list(DATOS.glob(f"{id_}*")):
        quitar(f)
    return {"ok": True}


@app.get("/api/voces")
def voces():
    lista = []
    for c in VOCES.iterdir():
        if (c / "datos.json").is_file() and (c / "voz.wav").is_file():
            lista.append({"id": c.name, **leer_json(c / "datos.json")})
    return sorted(lista, key=lambda v: v["nombre"].lower())


@app.post("/api/voces")
def guardar_voz(p: dict):
    nombre = str(p.get("nombre") or "").strip()[:60]
    if not nombre:
        raise Problema("Ponle un nombre a la voz.")
    d = leer_json(ruta_id(DATOS, p.get("resultado"), ".json"))
    ref = ruta_id(DATOS, p.get("resultado"), "_ref.wav")
    c = VOCES / nuevo_id()
    c.mkdir()
    shutil.copyfile(ref, c / "voz.wav")
    guardar_json(c / "datos.json", {"nombre": nombre, "texto": d.get("ref_texto", ""), "descripcion": d.get("descripcion", ""),
                                    "idioma": d.get("idioma"), "applio": d.get("applio"), "applio_nombre": d.get("applio_nombre")})
    return {"id": c.name}


@app.get("/api/voces/{id_}/audio")
def oir_voz(id_: str):
    return FileResponse(ruta_id(VOCES, id_, "") / "voz.wav")


@app.delete("/api/voces/{id_}")
def borrar_voz(id_: str):
    shutil.rmtree(ruta_id(VOCES, id_, ""))
    return {"ok": True}


@app.post("/api/abrir-carpeta")
def abrir_carpeta(cual: str = ""):
    if WINDOWS:
        os.startfile(VOCES_RVC if cual == "voces" else SALIDAS)
    return {"ok": True}


app.mount("/", StaticFiles(directory=BASE / "web", html=True))


def vigilar():
    """Suelta la tarjeta tras un rato sin uso (se elige en Ajustes) y cierra Voxforma 5 minutos despues de cerrar la ventana."""
    while True:
        time.sleep(20)
        if trabajo:
            continue
        ahora = time.time()
        if ahora - ultima_visita > 300 and not descarga.get("activa") and not AJUSTES["fondo"]:
            for m in MOTORES:
                m.matar()
            os._exit(0)
        for m in MOTORES:
            if m.vivo() and ahora - m.usado > AJUSTES["soltar"] * 60:
                m.matar()


# ---------------------------------------------------------------- buzon de pedidos
PEDIDOS, RESPUESTAS = BASE / "pedidos", BASE / "pedidos" / "respuestas"


def atender(nombre, texto):
    """Hace las ordenes de un pedido una tras otra con voxforma.py y va apuntando el resultado de cada una."""
    import voxforma
    respuesta, suyo = {"terminado": False, "ordenes": []}, ""       # suyo: el ultimo audio que hizo este pedido, para que «ultimo» no sea el de otro
    guardar_json(RESPUESTAS / f"{nombre}.json", respuesta)
    for linea in texto.splitlines():
        if not linea.strip() or linea.strip().startswith("#"):
            continue
        try:
            r = subprocess.run([PYTHON, str(BASE / "voxforma.py"), "--json", *voxforma.partir(linea)], cwd=str(PEDIDOS), stdin=subprocess.DEVNULL, capture_output=True,
                               creationflags=SIN_VENTANA, env={**os.environ, "VOXFORMA_BUZON": "1", "PYTHONUTF8": "1", "PYTHONNOUSERSITE": "1", "VOXFORMA_ULTIMO": suyo})
            salida = r.stdout.decode("utf-8", "replace")
            try:
                d = json.loads(salida)
            except ValueError:
                d = {"ok": r.returncode == 0, "texto": salida or r.stderr.decode("utf-8", "replace")}
        except Exception as e:
            d = {"ok": False, "error": str(e)}
        if d.get("audios"):
            suyo = d["audios"][-1].get("id") or suyo
        respuesta["ordenes"].append({"orden": linea.strip(), **d})
        guardar_json(RESPUESTAS / f"{nombre}.json", respuesta)
    respuesta["terminado"] = True
    guardar_json(RESPUESTAS / f"{nombre}.json", respuesta)


def buzon():
    """Cada .txt que aparece en «pedidos» es una lista de ordenes de voxforma. Es la misma terminal, para quien solo puede dejar archivos."""
    RESPUESTAS.mkdir(parents=True, exist_ok=True)
    while True:
        time.sleep(0.4)
        try:
            for f in sorted(PEDIDOS.glob("*.txt")):
                edad = time.time() - f.stat().st_mtime
                if 0 <= edad < 0.5:         # puede que aun se este escribiendo
                    continue
                if edad > 3600:             # quedo de otro dia: ya no se hace
                    os.replace(f, f.with_suffix(".caducado"))
                    continue
                if not trabajo and not descarga.get("activa") and str(Path(__file__).stat().st_mtime_ns) != VERSION:      # se actualizo: lo hara la version nueva
                    recargar_todo()
                    time.sleep(15)
                    continue
                texto = f.read_text(encoding="utf-8-sig")
                f.unlink()
                threading.Thread(target=atender, args=(f.stem, texto), daemon=True).start()
        except Exception as e:
            print("Buzón:", e)
            time.sleep(2)


if __name__ == "__main__":
    threading.Thread(target=vigilar, daemon=True).start()
    threading.Thread(target=buzon, daemon=True).start()
    poner_idioma_archivos()

    def al_abrir():
        for _ in range(100):
            if ocupado(PUERTO):
                break
            time.sleep(0.1)
        abrir_ventana()

    threading.Thread(target=al_abrir, daemon=True).start()
    print(f"Voxforma en {DIRECCION} (idioma del sistema: {idioma_sistema()}, en uso: {AJUSTES['idioma']})")
    uvicorn.run(app, host="127.0.0.1", port=PUERTO, log_level="warning")
