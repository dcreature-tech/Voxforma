"""Instalador de Voxforma: descarga Python, las librerias y los modelos, y lo deja listo para abrir.
Todo sale de sus paginas oficiales y se comprueba con su huella (piezas.json). Si se corta, sigue donde iba.
Se puede repetir para reparar o para poner una version nueva: no toca las voces ni los audios de la persona."""
import hashlib, json, os, queue, re, shutil, ssl, subprocess, sys, tarfile, threading, time, traceback, urllib.error, urllib.request
from pathlib import Path
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from idioma import idioma_en_uso
from funciones import FUNCIONES, PIEZAS, guardar_quitadas, instaladas, preguntar_tarjeta, tarjeta_antigua

ORIGEN = Path(__file__).resolve().parent.parent
ES = idioma_en_uso(ORIGEN) == "es"
WINDOWS = os.name == "nt"
OCULTO = {"creationflags": 0x08000000} if WINDOWS else {}
PROGRAMA = ("servidor.py", "voxforma.py", "voxforma.cmd", "voxforma.ico", "web", "motores", "librerias", "modelos", "README.md", "LICENSE", "TERCEROS.md",
            "Instalar - Install.bat", "Abrir Voxforma.bat", "Crear acceso directo en el escritorio.bat")
RETIRADAS = ("gradio", "gradio_client", "hf_gradio", "safehttpx", "groovy", "pandas", "matplotlib", "contourpy", "cycler", "kiwisolver", "pyparsing", "fonttools", "pillow", "python_dateutil",
             "pytz", "orjson", "pydub", "semantic_version", "tomlkit", "typer", "rich", "markdown_it_py", "mdurl", "pygments", "shellingham", "hf_xet", "httpx", "httpcore", "brotli")  # se instalaban antes y no hacen falta
CON_PRUEBAS = ("scipy", "sklearn", "numba", "numpy", "networkx", "sympy", "joblib", "llvmlite", "narwhals")       # traen pruebas para sus programadores
LARGO = 90              # con carpetas mas largas, Windows no puede crear algunos archivos de PyTorch
VC = "https://aka.ms/vs/17/release/vc_redist.x64.exe"


def d(es, en):
    return es if ES else en


class Fallo(Exception):
    pass


class Parado(Exception):
    pass


def tamano(b):
    return f"{b / 1e9:.1f} GB" if b >= 1e9 else f"{b / 1e6:.0f} MB"


def confianza():
    """Los certificados de Windows y ademas los de pip: en un Windows recien instalado faltan algunos."""
    c = ssl.create_default_context()
    try:
        from pip._vendor import certifi
        c.load_verify_locations(certifi.where())
    except Exception:
        pass
    return c


# ---------------------------------------------------------------- comprobaciones
def tarjeta():
    """(nombre, GB, version del controlador, si es demasiado antigua) de la tarjeta NVIDIA, o None."""
    try:
        nombre, memoria, version = preguntar_tarjeta("name,memory.total,driver_version")
        return nombre, round(int(float(memoria)) / 1024), int(version.split(".")[0]), tarjeta_antigua(nombre)
    except (TypeError, ValueError):
        pass


def aviso_tarjeta(t):
    if not t:
        return d("No encuentro una tarjeta NVIDIA. Voxforma debería funcionar, pero usará el procesador y será mucho más lento.", "No NVIDIA graphics card was found. Voxforma should work, but it will use the processor and be much slower.")
    if t[3]:
        return d(f"La {t[0]} es antigua. Voxforma debería funcionar, pero usará el procesador en lugar de la tarjeta y será mucho más lento. Para usar la tarjeta hace falta una GTX 16, una RTX 20 o más nueva.",
                 f"The {t[0]} is an older card. Voxforma should work, but it will use the processor instead of the card and be much slower. To use the card you need a GTX 16, RTX 20 or newer.")
    if t[2] < 528 or "RTX 50" in t[0] and t[2] < 572:
        return d("El controlador de la tarjeta es antiguo. Actualízalo en nvidia.com antes de usar Voxforma.", "The graphics card driver is old. Update it at nvidia.com before using Voxforma.")
    if t[1] < 8:
        return d(f"La tarjeta tiene {t[1]} GB de memoria. Está pensado para 8 GB: algunas funciones pueden fallar.", f"The card has {t[1]} GB of memory. Voxforma is designed for 8 GB: some features may fail.")


def carpeta_propuesta():
    """Esta misma carpeta si sirve; si esta en Descargas, en la nube o con acentos, C:\\Voxforma."""
    if not WINDOWS:
        return ORIGEN
    de_paso = ("downloads", "descargas", "desktop", "escritorio", "temp", "onedrive", "dropbox", "documents", "documentos")
    if not problema_carpeta(ORIGEN) and not any(p.lower().split(" - ")[0] in de_paso for p in ORIGEN.parts):
        return ORIGEN
    return Path(os.environ.get("SystemDrive", "C:") + "\\Voxforma")


def problema_carpeta(c):
    t = str(c)
    if not t.isascii():
        return d("La ruta de la carpeta no puede llevar acentos, ñ ni otros símbolos.", "The folder path cannot contain accents or other special characters.")
    if WINDOWS and (not re.match(r"[A-Za-z]:[\\/]", t) or re.search(r'[<>:"|?*]', t[2:])):
        return d("Escribe la ruta completa, como C:\\Voxforma.", "Type the full path, such as C:\\Voxforma.")
    if len(t) > LARGO:
        return d("La ruta de la carpeta es demasiado larga. Elige una más corta, como C:\\Voxforma.", "The folder path is too long. Choose a shorter one, such as C:\\Voxforma.")
    if WINDOWS and len(Path(t).parts) < 2:
        return d("Elige una carpeta, no el disco entero.", "Choose a folder, not the whole drive.")
    if Path(t).is_file():
        return d("Eso es un archivo, no una carpeta.", "That is a file, not a folder.")


def disco_libre(c):
    c = Path(c)
    while not c.exists() and c.parent != c:
        c = c.parent
    return shutil.disk_usage(c).free


def ya_puestas(base):
    """Las funciones de una instalacion terminada en esa carpeta."""
    base = Path(base)
    return set() if (base / "registro/elegido.json").is_file() or not (base / "python").is_dir() else set(instaladas(base))


def elegidas_antes(base):
    """Que marcar al abrir: lo que se eligio si quedo a medias, lo que hay si ya esta instalado, o todo."""
    try:
        return {g for g in json.loads((Path(base) / "registro/elegido.json").read_text(encoding="utf-8")) if g in FUNCIONES}
    except (OSError, ValueError, TypeError):
        pass
    return ya_puestas(base) or set(FUNCIONES)


# ---------------------------------------------------------------- trabajo
class Instalacion:
    def __init__(self, base, funciones, contar=lambda **k: None):
        self.base, self.contar, self.parar = Path(base), contar, threading.Event()
        self.funciones = set(funciones) | ya_puestas(base)      # el instalador anade; para quitar estan los ajustes de Voxforma
        self.piezas = [p for p in PIEZAS if p["grupo"] == "librerias" or self.funciones & set(p["para"]) and not p.get("a_pedido")]
        vistas = set()          # los dos modelos de voz comparten archivos: cada uno se descarga y ocupa una sola vez
        self.repetidas = {p["destino"] for p in self.piezas if p["sha256"] in vistas or vistas.add(p["sha256"])}
        self.total, self.hecho = sum(self.peso(p) for p in self.piezas), 0
        self.ssl, self.registro, self.apuntes = None, None, {}

    # ---- cuanto falta
    def peso(self, p):
        return 0 if p["destino"] in self.repetidas else p["bytes"]

    def ruta(self, p):
        return self.base / "descargas" / p["destino"] if p["grupo"] == "librerias" else self.base / p["destino"]

    def firma(self):
        return hashlib.sha256("".join(sorted(p["sha256"] for p in PIEZAS if p["grupo"] == "librerias")).encode()).hexdigest()

    def librerias_listas(self):
        try:
            if (self.base / "python/voxforma.txt").read_text() == self.firma():
                return True
        except OSError:
            pass
        sitio = self.base / "python/Lib/site-packages"      # otra version de Voxforma con las mismas librerias, o mas: no se vuelven a descargar
        return sitio.is_dir() and all((sitio / ("-".join(p["destino"].split("-")[:2]) + ".dist-info" if p["destino"].endswith(".whl") else p["destino"].split("-")[0])).is_dir()
                                      for p in PIEZAS if p["grupo"] == "librerias")

    def falta(self):
        """(por descargar, espacio que hace falta en el disco)"""
        baja = 0
        for p in self.piezas:
            r = self.ruta(p)
            if p["grupo"] == "librerias" and self.librerias_listas() or r.is_file() and (p.get("aprox") or r.stat().st_size == p["bytes"]):
                continue
            if any(x["sha256"] == p["sha256"] and x is not p and self.ruta(x).is_file() and self.ruta(x).stat().st_size == x["bytes"] for x in PIEZAS):
                continue
            q = r.with_name(r.name + ".parcial")
            baja += max(0, self.peso(p) - (q.stat().st_size if q.is_file() else 0))
        return baja, baja + (0 if self.librerias_listas() else int(6e9))

    # ---- apuntes
    def decir(self, texto):
        print(texto, flush=True) if sys.stdout else None
        if self.registro:
            self.registro.write(f"{time.strftime('%H:%M:%S')} {texto}\n")
        self.contar(paso=texto)

    def vigilar(self):
        if self.parar.is_set():
            raise Parado

    # ---- descargar
    def comprobar(self, r, sha):
        h = hashlib.sha256()
        with open(r, "rb") as f:
            while b := f.read(4 << 20):
                self.vigilar()
                h.update(b)
        return h.hexdigest() == sha

    def bajar(self, p):
        r, base = self.ruta(p), self.hecho
        clave, nombre = p["destino"], p["destino"].split("/")[-1]
        def avance(n):
            self.hecho = base + min(n, self.peso(p))
            self.contar(hecho=self.hecho, total=self.total, archivo=nombre)
        avance(0)
        if r.is_file():
            s = r.stat()
            if self.apuntes.get(clave) == [p["sha256"], s.st_size, int(s.st_mtime)] or self.comprobar(r, p["sha256"]):
                self.apuntar(clave, p, r)
                self.juntar(p, r)
                return avance(p["bytes"])
            r.unlink()
        igual = self.gemela(p)
        r.parent.mkdir(parents=True, exist_ok=True)
        q = r.with_name(r.name + ".parcial")
        if igual:                       # el mismo archivo ya esta en otra carpeta: ni se descarga ni ocupa dos veces
            q.unlink(missing_ok=True)
            try:
                os.link(igual, q)
            except OSError:             # el disco no admite enlaces (exFAT)
                shutil.copyfile(igual, q)
        fallos, motivo = 0, ""
        while not igual:
            self.vigilar()
            url, antes = p["url"][fallos // 3 % len(p["url"])], q.stat().st_size if q.is_file() else 0
            try:
                self.traer(url, q, antes, avance)
                if self.comprobar(q, p["sha256"]):
                    break
                q.unlink()
                motivo = d("el archivo llegó dañado", "the file arrived damaged")
            except urllib.error.HTTPError as e:
                motivo = f"HTTP {e.code}"
                if e.code == 416:       # el trozo guardado ya no cuadra con el archivo
                    q.unlink(missing_ok=True)
            except (OSError, ValueError, urllib.error.URLError, __import__("http.client").client.HTTPException) as e:
                if getattr(e, "errno", None) == 28:
                    raise Fallo(d("Se llenó el disco. Libera espacio y vuelve a intentarlo.", "The disk is full. Free up some space and try again."))
                motivo = str(getattr(e, "reason", e)) or type(e).__name__
            fallos = 0 if q.is_file() and q.stat().st_size > antes + (5 << 20) else fallos + 1
            self.registro.write(f"{time.strftime('%H:%M:%S')} {nombre}: {motivo} ({url})\n")
            if fallos >= 8:
                raise Fallo(d(f"No se pudo descargar {nombre}: {motivo}. Revisa la conexión a internet y vuelve a intentarlo: sigue donde iba.",
                              f"{nombre} could not be downloaded: {motivo}. Check your internet connection and try again: it continues where it left off."))
            self.contar(archivo=d("Reintentando ", "Retrying ") + nombre)
            for _ in range(min(20, 2 ** fallos)):
                self.vigilar()
                time.sleep(1)
        for intento in range(20):       # el antivirus puede tenerlo abierto un momento
            try:
                os.replace(q, r)
                break
            except PermissionError:
                time.sleep(1)
        else:
            raise Fallo(d(f"Windows no deja guardar {nombre}. Puede ser el antivirus.", f"Windows does not allow saving {nombre}. It may be the antivirus."))
        self.apuntar(clave, p, r)
        avance(p["bytes"])

    def gemela(self, p):
        """Otro archivo ya instalado y comprobado con el mismo contenido, o None."""
        for x in PIEZAS:
            r = self.ruta(x)
            if x["sha256"] == p["sha256"] and x["destino"] != p["destino"] and r.is_file():
                s = r.stat()
                if self.apuntes.get(x["destino"]) == [p["sha256"], s.st_size, int(s.st_mtime)]:
                    return r
                if s.st_size == p["bytes"] and self.comprobar(r, p["sha256"]):
                    self.apuntar(x["destino"], x, r)
                    return r

    def juntar(self, p, r):
        """En una instalacion anterior habia dos copias del mismo archivo: deja una sola en el disco, visible en las dos carpetas."""
        igual = self.gemela(p)
        if not igual or p["bytes"] < 1 << 20 or os.path.samefile(igual, r):
            return
        q = r.with_name(r.name + ".parcial")
        try:
            q.unlink(missing_ok=True)
            os.link(igual, q)
            os.replace(q, r)
            self.apuntar(p["destino"], p, r)
        except OSError:                 # sin enlaces o con el archivo en uso: se queda como estaba
            try:
                q.unlink(missing_ok=True)
            except OSError:
                pass

    def traer(self, url, q, desde, avance):
        cabeceras = {"User-Agent": "Voxforma", **({"Range": f"bytes={desde}-"} if desde else {})}
        with urllib.request.urlopen(urllib.request.Request(url, headers=cabeceras), timeout=40, context=self.ssl) as s:
            if desde and s.status != 206:
                desde = 0
            largo = s.headers.get("Content-Length")
            fin = desde + int(largo) if largo else None
            with open(q, "ab" if desde else "wb") as f:
                n = desde
                while b := s.read(1 << 20):
                    self.vigilar()
                    f.write(b)
                    n += len(b)
                    avance(n)
            if fin and n < fin:
                raise OSError(d("se cortó la conexión", "the connection was lost"))

    def apuntar(self, clave, p, r):
        s = r.stat()
        self.apuntes[clave] = [p["sha256"], s.st_size, int(s.st_mtime)]
        (self.base / "registro/instalado.json").write_text(json.dumps(self.apuntes, indent=0), encoding="utf-8")

    # ---- instalar
    def correr(self, orden, fallo, **k):
        p = subprocess.Popen([str(x) for x in orden], stdout=self.registro, stderr=subprocess.STDOUT, stdin=subprocess.DEVNULL, cwd=str(self.base),
                             env={**{a: b for a, b in os.environ.items() if not a.startswith(("PYTHON", "PIP_"))}, "PYTHONNOUSERSITE": "1", "PYTHONUTF8": "1", "PIP_CONFIG_FILE": os.devnull}, **OCULTO)
        while p.poll() is None:
            if self.parar.is_set():
                p.kill()
                p.wait()
                raise Parado
            time.sleep(0.2)
        if p.returncode and fallo:
            raise Fallo(fallo)
        return p.returncode

    def poner_programa(self):
        if ORIGEN == self.base:
            return
        for n in PROGRAMA:
            o, a = ORIGEN / n, self.base / n
            if o.is_dir():
                shutil.copytree(o, a, dirs_exist_ok=True, copy_function=shutil.copyfile, ignore=shutil.ignore_patterns("__pycache__", "*.parcial"))
            elif o.is_file():
                shutil.copyfile(o, a)
        if not (self.base / "config.json").is_file():
            shutil.copyfile(ORIGEN / "config.json", self.base / "config.json")

    def poner_librerias(self):
        final, nuevo = self.base / "python", self.base / "python_preparando"
        for p in (p for p in self.piezas if p["grupo"] == "librerias"):
            self.bajar(p)
        self.decir(d("Instalando las librerías. Tarda unos minutos", "Installing the libraries. This takes a few minutes"))
        self.contar(ocupado=True, archivo="")
        self.quitar_restos()
        n = 2
        while nuevo.exists():           # algo de un intento anterior sigue en uso: se hace en otra carpeta
            nuevo, n = self.base / f"python_preparando{n}", n + 1
        shutil.copytree(sys.base_prefix, nuevo, copy_function=shutil.copyfile, ignore=shutil.ignore_patterns("__pycache__", "voxforma.txt"))
        py = nuevo / ("python.exe" if WINDOWS else "bin/python3")
        ruedas = [self.ruta(p) for p in self.piezas if p["grupo"] == "librerias"]
        pip = [py, "-I", "-m", "pip", "install", "--no-deps", "--no-index", "--no-warn-script-location", "--disable-pip-version-check", "--no-cache-dir"]
        fallo = d("No se pudieron instalar las librerías.", "The libraries could not be installed.")
        self.correr([*pip, *(r for r in ruedas if r.suffix == ".whl")], fallo)
        sitio = nuevo / "Lib/site-packages"
        for r in (r for r in ruedas if r.suffix != ".whl"):        # solo sox: es Python puro y no publica paquete ya hecho
            with tarfile.open(r) as t:
                for m in t.getmembers():
                    partes = m.name.split("/")
                    if m.isfile() and len(partes) > 2 and partes[1] == "sox" and ".." not in partes:
                        destino = sitio.joinpath(*partes[1:])
                        destino.parent.mkdir(parents=True, exist_ok=True)
                        destino.write_bytes(t.extractfile(m).read())
        self.aligerar(sitio)
        self.visual()
        self.decir(d("Comprobando que todo carga", "Checking that everything loads"))
        prueba = ("import torch,torchaudio,transformers,qwen_tts,librosa,faiss,torchcrepe,torchfcpe,noisereduce,soundfile,onnxruntime,scipy,scipy.signal,sklearn.cluster,numba,sympy,local_attention,hyper_connections,accelerate,transformers.models.auto,fastapi,uvicorn,psutil,multipart;"
                  "print(torch.__version__,'CUDA',torch.cuda.is_available())")
        self.correr([py, "-c", prueba], d("Alguna librería no carga en este equipo.", "One of the libraries does not load on this computer."))
        if final.exists():
            viejo = self.base / f"python_viejo{int(time.time())}"
            try:
                os.replace(final, viejo)
            except OSError:
                raise Fallo(d("Voxforma está abierto. Ciérralo y pulsa Reintentar.", "Voxforma is open. Close it and press Retry."))
        (nuevo / "voxforma.txt").write_text(self.firma())
        for intento in range(20):
            try:
                os.replace(nuevo, final)     # solo cuenta como instalado si todo lo anterior salio bien
                break
            except OSError:
                time.sleep(1)
        else:
            raise Fallo(d("Windows no deja terminar la instalación. Puede ser el antivirus. Pulsa Reintentar.", "Windows does not allow the installation to finish. It may be the antivirus. Press Retry."))
        shutil.rmtree(self.base / "descargas", ignore_errors=True)
        self.quitar_restos()
        self.contar(ocupado=False)

    def aligerar(self, sitio):
        """Quita de las librerias lo que Voxforma no usa: las retiradas, sus pruebas y lo que solo sirve para programar en C++."""
        fuera = []
        for ficha in sitio.glob("*.dist-info"):
            if re.sub(r"[-_.]+", "_", ficha.name.split("-")[0]).lower() in RETIRADAS:
                try:
                    partes = {l.split("/")[0].split(",")[0] for l in (ficha / "RECORD").read_text(encoding="utf-8").splitlines()}
                except OSError:
                    continue
                fuera += [sitio / x for x in partes if x not in ("", ".", "..", "__pycache__") and not x.startswith('"')] + [ficha]
        fuera += [t for n in CON_PRUEBAS for t in (sitio / n).rglob("tests") if t.is_dir()]
        fuera += [sitio / "torch/include", sitio / "torch/share/cmake", *(sitio / "torch/lib").glob("*.lib"), *(sitio / "torchfcpe/assets").glob("*.pt")]    # fcpe usa el de modelos
        for f in fuera:
            try:
                shutil.rmtree(f, ignore_errors=True) if f.is_dir() else f.unlink(missing_ok=True)
            except OSError:
                pass

    def quitar_restos(self):
        for c in [*self.base.glob("python_preparando*"), *self.base.glob("python_viejo*")]:
            shutil.rmtree(c, ignore_errors=True)

    def visual(self):
        """PyTorch necesita las librerias de Visual C++ de Microsoft. Casi todos los equipos ya las tienen."""
        if not WINDOWS or (Path(os.environ.get("SystemRoot", r"C:\Windows")) / "System32/msvcp140.dll").is_file():
            return
        self.decir(d("Instalando Visual C++ de Microsoft. Windows te pedirá permiso", "Installing Microsoft Visual C++. Windows will ask for permission"))
        r = self.base / "descargas/vc_redist.x64.exe"
        try:
            self.traer(VC, r, 0, lambda n: None)
            firma = subprocess.run(["powershell.exe", "-NoProfile", "-NonInteractive", "-Command", "$s=Get-AuthenticodeSignature -LiteralPath $env:VF_ARCHIVO; if($s.Status -eq 'Valid' -and $s.SignerCertificate.Subject -like '*O=Microsoft Corporation*'){'bien'}"],
                                   capture_output=True, text=True, env={**os.environ, "VF_ARCHIVO": str(r)}, stdin=subprocess.DEVNULL, **OCULTO).stdout
            if "bien" not in firma:
                raise OSError("firma")
            os.startfile(str(r), "runas", "/install /passive /norestart")
            for _ in range(300):
                self.vigilar()
                time.sleep(1)
                if (Path(os.environ.get("SystemRoot", r"C:\Windows")) / "System32/msvcp140.dll").is_file():
                    time.sleep(8)
                    return
        except OSError as e:
            self.registro.write(f"Visual C++: {e}\n")
        raise Fallo(d(f"Falta Visual C++ de Microsoft. Instálalo desde {VC} y pulsa Reintentar.", f"Microsoft Visual C++ is missing. Install it from {VC} and press Retry."))

    def abrir_registro(self):
        try:
            (self.base / "registro").mkdir(parents=True, exist_ok=True)
            self.registro = open(self.base / "registro/instalacion.txt", "a", encoding="utf-8", buffering=1)
        except OSError:
            raise Fallo(d("Windows no deja escribir en esa carpeta. Elige otra.", "Windows does not allow writing to that folder. Choose another one."))
        try:
            self.apuntes = json.loads((self.base / "registro/instalado.json").read_text(encoding="utf-8"))
        except (OSError, ValueError):
            pass

    def solo_modelos(self, funcion=None, uno=None):
        """Descarga los modelos que le faltan a esa funcion, o solo uno, con Voxforma abierto. Lo usa «Anadir» en Ajustes."""
        self.piezas = [p for p in (PIEZAS if uno else self.piezas) if (p["destino"] == uno if uno else funcion in p.get("para", ())) and not (self.ruta(p).is_file() and self.ruta(p).stat().st_size == p["bytes"])]
        self.repetidas = {p["destino"] for p in self.piezas for x in PIEZAS if x["sha256"] == p["sha256"] and x is not p and self.ruta(x).is_file()}      # ya estan en otra carpeta
        self.total, self.ssl = sum(self.peso(p) for p in self.piezas), confianza()
        self.abrir_registro()
        try:
            hay, libre = (self.falta()[0], disco_libre(self.base))
            if libre < hay + (200 << 20):
                raise Fallo(d(f"No hay espacio: hacen falta {tamano(hay)} y quedan {tamano(libre)}.", f"Not enough space: {tamano(hay)} are needed and {tamano(libre)} are free."))
            for p in self.piezas:
                self.bajar(p)
        finally:
            self.registro.close()

    def todo(self):
        fallo = problema_carpeta(self.base)
        if fallo:
            raise Fallo(fallo)
        self.abrir_registro()
        self.ssl = confianza()
        (self.base / "registro/elegido.json").write_text(json.dumps(sorted(self.funciones)), encoding="utf-8")
        guardar_quitadas(self.base, set(FUNCIONES) - self.funciones)
        libre, (_, hace_falta) = disco_libre(self.base), self.falta()
        if libre < hace_falta:
            raise Fallo(d(f"No hay espacio: hacen falta {tamano(hace_falta)} y quedan {tamano(libre)}.", f"Not enough space: {tamano(hace_falta)} are needed and {tamano(libre)} are free."))
        self.decir(d("Copiando el programa", "Copying the program"))
        if ORIGEN != self.base and (self.base / "python").is_dir() and (self.base / "voxforma.py").is_file():
            self.correr([self.base / "python/python.exe", self.base / "voxforma.py", "cerrar"], None)       # si esta abierto, se cierra para actualizarlo
        self.poner_programa()
        self.hecho = 0
        self.decir(d("Descargando las librerías", "Downloading the libraries"))
        if self.librerias_listas():
            self.hecho = sum(self.peso(p) for p in self.piezas if p["grupo"] == "librerias")
            self.aligerar(self.base / "python/Lib/site-packages")
            (self.base / "python/voxforma.txt").write_text(self.firma())
        else:
            self.poner_librerias()
        self.decir(d("Descargando los modelos", "Downloading the models"))
        for p in (p for p in self.piezas if p["grupo"] != "librerias"):
            self.bajar(p)
        for c in ("voces RVC", "voces", "salidas"):
            (self.base / c).mkdir(exist_ok=True)
        (self.base / "registro/elegido.json").unlink(missing_ok=True)       # terminada: desde ahora manda lo que haya en la carpeta
        self.decir(d("Listo", "Done"))


def acceso_directo(base):
    guion = ("$b=$env:VF_BASE+'\\'; $s=(New-Object -ComObject WScript.Shell).CreateShortcut([Environment]::GetFolderPath('Desktop')+'\\Voxforma.lnk'); $s.TargetPath=$b+'python\\pythonw.exe';"
             "$s.Arguments=[char]34+$b+'servidor.py'+[char]34; $s.WorkingDirectory=$b; $s.IconLocation=$b+'voxforma.ico'; $s.Save(); if(Test-Path -LiteralPath $s.FullName){'bien'}")
    return "bien" in subprocess.run(["powershell.exe", "-NoProfile", "-NonInteractive", "-ExecutionPolicy", "Bypass", "-Command", guion], env={**os.environ, "VF_BASE": str(base)}, stdin=subprocess.DEVNULL, timeout=60, capture_output=True, text=True, **OCULTO).stdout


def abrir(base):
    subprocess.Popen([str(base / "python/pythonw.exe"), str(base / "servidor.py")], cwd=str(base), stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                     **({"creationflags": 0x00000008} if WINDOWS else {}))


# ---------------------------------------------------------------- ventana
FONDO, PANEL, LINEA, TEXTO, TENUE, MANGO, ROSA, TINTA = "#181818", "#242424", "#3a3a3a", "#f2f2ef", "#b0b0ac", "#ffb627", "#ff8095", "#1d1503"


def ventana():
    import tkinter as tk
    from tkinter import filedialog, font
    if WINDOWS:
        import ctypes
        try:
            ctypes.windll.shcore.SetProcessDpiAwareness(1)
        except (OSError, AttributeError):
            pass
    v = tk.Tk()
    e = max(1.0, v.winfo_fpixels("1i") / 96)
    x = lambda n: round(n * e)
    v.title(d("Instalar Voxforma", "Install Voxforma"))
    v.configure(bg=FONDO)
    v.resizable(False, False)
    try:
        v.iconbitmap(str(ORIGEN / "voxforma.ico"))
    except tk.TclError:
        pass
    familia = "Segoe UI" if "Segoe UI" in font.families() else "TkDefaultFont"
    F = lambda n, peso="normal": (familia, -x(n), peso)
    ancho, alto = x(640), x(600)
    v.geometry(f"{ancho}x{alto}+{max(0, (v.winfo_screenwidth() - ancho) // 2)}+{max(0, (v.winfo_screenheight() - alto) // 3)}")
    cola, est = queue.Queue(), {"obra": None, "fin": False}
    marco = tk.Frame(v, bg=FONDO, padx=x(36), pady=x(28))
    marco.pack(fill="both", expand=True)

    def texto(padre, t, n=15, color=TEXTO, peso="normal", **k):
        return tk.Label(padre, text=t, font=F(n, peso), fg=color, bg=padre["bg"], justify="left", anchor="w", wraplength=k.pop("ancho", x(568)), **k)

    def boton(padre, t, hacer, principal=False):
        b = tk.Button(padre, text=t, command=hacer, font=F(15, "bold" if principal else "normal"), relief="flat", bd=0, cursor="hand2", padx=x(20), pady=x(9),
                      bg=MANGO if principal else PANEL, fg=TINTA if principal else TEXTO, activebackground="#ffc95c" if principal else LINEA, activeforeground=TINTA if principal else TEXTO,
                      disabledforeground="#8a8a86", highlightthickness=x(2), highlightbackground=FONDO, highlightcolor=TEXTO)
        b.bind("<Return>", lambda _: b.invoke())
        return b

    def limpiar():
        for w in marco.winfo_children():
            w.destroy()

    def inicio(aviso=None):
        limpiar()
        v.protocol("WM_DELETE_WINDOW", v.destroy)
        texto(marco, "Voxforma", 30, peso="bold").pack(anchor="w")
        texto(marco, d("Se descargará todo lo necesario para usarlo sin internet.", "Everything needed to use it offline will be downloaded."), 15, TENUE).pack(anchor="w", pady=(x(2), x(18)))
        carpeta = tk.StringVar(value=str(est.get("carpeta") or carpeta_propuesta()))
        marcar = est.get("funciones") or elegidas_antes(carpeta.get())
        quiere = {f: tk.BooleanVar(value=f in marcar) for f in FUNCIONES}
        elegidas = lambda: {f for f, q in quiere.items() if q.get()}
        texto(marco, d("Dónde se instala", "Where to install"), 15, peso="bold").pack(anchor="w")
        fila = tk.Frame(marco, bg=FONDO)
        fila.pack(fill="x", pady=(x(6), x(18)))
        caja = tk.Entry(fila, textvariable=carpeta, font=F(15), bg=PANEL, fg=TEXTO, insertbackground=TEXTO, relief="flat", highlightthickness=x(1), highlightbackground=LINEA, highlightcolor=MANGO)
        caja.pack(side="left", fill="x", expand=True, ipady=x(8), ipadx=x(6))

        def elegir():
            c = filedialog.askdirectory(parent=v, mustexist=False)
            if c:
                c = Path(c)
                carpeta.set(str(c if c.name.lower() == "voxforma" or (c / "servidor.py").is_file() else c / "Voxforma"))
        boton(fila, d("Cambiar", "Change"), elegir).pack(side="left", padx=(x(10), 0))
        texto(marco, d("Qué se instala", "What to install"), 15, peso="bold").pack(anchor="w")
        cajas, textos = {}, {"inventar": d("Inventar: crear una voz con una descripción", "Create: make a voice from a description"), "clonar": d("Clonar: copiar la voz de un audio", "Clone: copy the voice in a recording"),
                             "convertir": d("Convertir: cambiar la voz de una canción o grabación", "Convert: change the voice in a song or recording"),
                             "separar": d("Separar: apartar voces, música y personas", "Separate: split vocals, music and people"), "entrenar": d("Entrenar: crear voces con tus audios", "Train: make voices from your recordings")}
        for f in FUNCIONES:
            cajas[f] = tk.Checkbutton(marco, text=textos[f], variable=quiere[f], font=F(15), fg=TEXTO, bg=FONDO, selectcolor=PANEL, disabledforeground=TENUE,
                                      activebackground=FONDO, activeforeground=TEXTO, highlightthickness=0, bd=0, anchor="w", padx=0)
            cajas[f].pack(anchor="w", pady=(x(4), 0))
        nota = texto(marco, "", 14, TENUE)
        nota.pack(anchor="w", pady=(x(6), x(10)))
        resumen = texto(marco, "", 15, TENUE)
        resumen.pack(anchor="w")
        t = est.setdefault("tarjeta", tarjeta())
        if t:
            texto(marco, d(f"Tarjeta gráfica: {t[0]}, {t[1]} GB", f"Graphics card: {t[0]}, {t[1]} GB"), 15, TENUE).pack(anchor="w", pady=(x(2), 0))
        if aviso_tarjeta(t):
            texto(marco, aviso_tarjeta(t), 14, MANGO).pack(anchor="w", pady=(x(6), 0))
        error = texto(marco, aviso or "", 14, ROSA)
        error.pack(anchor="w", pady=(x(8), 0))
        pie = tk.Frame(marco, bg=FONDO)
        pie.pack(side="bottom", fill="x")
        ir = boton(pie, d("Instalar", "Install"), lambda: empezar(Path(carpeta.get().strip()), elegidas()), True)
        ir.pack(side="right")

        def mirar(*_):
            c = Path(carpeta.get().strip() or ".")
            mal = problema_carpeta(c) if carpeta.get().strip() else d("Elige una carpeta.", "Choose a folder.")
            ya = ya_puestas(c)
            for f in ya:
                if not quiere[f].get():
                    return quiere[f].set(True)      # vuelve a llamar aqui
            q = elegidas()
            mal = mal or (None if q else d("Marca al menos una función.", "Tick at least one feature."))
            if not mal:
                baja, hace = Instalacion(c, elegidas()).falta()
                try:
                    libre = disco_libre(c)
                except OSError:
                    libre, mal = 0, d("Ese disco no existe.", "That drive does not exist.")
                resumen.config(text=d(f"Descarga: {tamano(baja)}. Espacio que hace falta: {tamano(hace)}. Libre: {tamano(libre)}.", f"Download: {tamano(baja)}. Space needed: {tamano(hace)}. Free: {tamano(libre)}."))
                if not mal and libre < hace:
                    mal = d("No hay espacio suficiente en ese disco.", "There is not enough space on that drive.")
                ir.config(text=d("Instalar", "Install") if hace else d("Reparar", "Repair"))
            error.config(text=mal or aviso or "")
            ir.config(state="disabled" if mal else "normal")
            for f in FUNCIONES:         # lo que cada una suma a las demas marcadas: varias comparten archivos
                mas = Instalacion(c, q | {f}).total - Instalacion(c, q - {f}).total
                cajas[f].config(state="disabled" if f in ya else "normal", text=textos[f] + (d("  (instalada)", "  (installed)") if f in ya else f"  (+{tamano(mas)})"))
            nota.config(text=d("Sin Clonar, Inventar solo admite textos de hasta 600 caracteres.", "Without Clone, Create only accepts texts of up to 600 characters.") if "inventar" in q and "clonar" not in q else
                        d("Lo que no marques se puede añadir después desde los ajustes de Voxforma.", "Anything you leave out can be added later from Voxforma's settings."))

        propuestas = [elegidas_antes(carpeta.get())]

        def otra_carpeta(*_):           # si esa carpeta ya tiene una instalacion, se marca lo que hay en ella
            nuevas = elegidas_antes(carpeta.get().strip() or ".")
            if nuevas != propuestas[0]:
                propuestas[0] = nuevas
                for g in FUNCIONES:
                    quiere[g].set(g in nuevas)
            mirar()
        carpeta.trace_add("write", otra_carpeta)
        for q in quiere.values():
            q.trace_add("write", mirar)
        mirar()
        ir.focus_set()

    def empezar(carpeta, funciones):
        est.update(carpeta=carpeta, funciones=funciones, fin=False, marcas=[], ocupado=False)
        limpiar()
        paso = texto(marco, d("Preparando", "Preparing"), 24, peso="bold")
        paso.pack(anchor="w", pady=(x(60), x(6)))
        archivo = texto(marco, " ", 14, TENUE)
        archivo.pack(anchor="w")
        barra = tk.Canvas(marco, height=x(14), bg=PANEL, highlightthickness=0)
        barra.pack(fill="x", pady=(x(24), x(10)))
        cuenta = texto(marco, " ", 15)
        cuenta.pack(anchor="w")
        texto(marco, d("Puedes usar la computadora mientras tanto. Si cierras esta ventana, la próxima vez sigue donde iba.", "You can use the computer in the meantime. If you close this window, it will continue where it left off next time."), 14, TENUE).pack(anchor="w", pady=(x(22), 0))
        pie = tk.Frame(marco, bg=FONDO)
        pie.pack(side="bottom", fill="x")
        parar = boton(pie, d("Detener", "Stop"), lambda: (obra.parar.set(), parar.config(state="disabled", text=d("Deteniendo", "Stopping"))))
        parar.pack(side="right")
        obra = est["obra"] = Instalacion(carpeta, funciones, lambda **k: cola.put((obra, k)))

        def cerrar():
            obra.parar.set()
            v.after(300, v.destroy)
        v.protocol("WM_DELETE_WINDOW", cerrar)

        def trabajar():
            despierto(True)
            try:
                obra.todo()
                try:
                    est["acceso"] = WINDOWS and acceso_directo(obra.base)
                except (OSError, subprocess.SubprocessError):
                    est["acceso"] = False
                cola.put((obra, {"final": True}))
            except Parado:
                cola.put((obra, {"parado": True}))
            except Fallo as f:
                cola.put((obra, {"error": str(f)}))
            except Exception as f:
                if obra.registro:
                    obra.registro.write(traceback.format_exc())
                cola.put((obra, {"error": d(f"Algo falló: {f}", f"Something failed: {f}")}))
            finally:
                despierto(False)
        threading.Thread(target=trabajar, daemon=True).start()
        fraccion, vaiven = [0.0], [0]

        def pintar():
            barra.delete("all")
            w, h = barra.winfo_width(), barra.winfo_height()
            if est["ocupado"]:
                vaiven[0] = (vaiven[0] + x(6)) % (w + x(160))
                barra.create_rectangle(vaiven[0] - x(160), 0, vaiven[0], h, fill=MANGO, width=0)
            else:
                barra.create_rectangle(0, 0, w * fraccion[0], h, fill=MANGO, width=0)

        def leer():
            try:
                while True:
                    de, k = cola.get_nowait()
                    if de is not obra:
                        continue
                    if "paso" in k:
                        paso.config(text=k["paso"])
                    if "ocupado" in k:
                        est["ocupado"] = k["ocupado"]
                        cuenta.config(text=" ")
                        est["marcas"] = []
                    if "archivo" in k:
                        archivo.config(text=k["archivo"] or " ")
                    if "hecho" in k:
                        est["cifras"] = k["hecho"], k["total"]
                    if "final" in k:
                        return final()
                    if "parado" in k:
                        return inicio()
                    if "error" in k:
                        return mal(k["error"])
            except queue.Empty:
                pass
            if est.get("cifras") and not est["ocupado"]:
                h, t = est["cifras"]
                fraccion[0] = h / t
                m, ahora = est["marcas"], time.time()
                m.append((ahora, h))
                while m[0][0] < ahora - 15:
                    m.pop(0)
                ritmo = (h - m[0][1]) / max(0.1, ahora - m[0][0]) if ahora - m[0][0] > 2 else 0
                quedan = (t - h) / ritmo if ritmo > 1e4 else None
                resto = "" if not quedan or quedan > 86400 else d(f"  Quedan unos {round(quedan / 60)} min", f"  About {round(quedan / 60)} min left") if quedan > 90 else d("  Queda poco", "  Almost there")
                cuenta.config(text=d(f"{tamano(h)} de {tamano(t)}", f"{tamano(h)} of {tamano(t)}") + (f"  {ritmo / 1e6:.1f} MB/s" if ritmo > 1e4 else "") + resto)
            pintar()
            v.after(60 if est["ocupado"] else 200, leer)
        leer()

    def mal(motivo):
        limpiar()
        v.protocol("WM_DELETE_WINDOW", v.destroy)
        texto(marco, d("No se pudo terminar", "Could not finish"), 24, peso="bold").pack(anchor="w", pady=(x(60), x(10)))
        texto(marco, motivo, 15).pack(anchor="w")
        texto(marco, d(f"El detalle está en {est['carpeta']}\\registro\\instalacion.txt", f"Details are in {est['carpeta']}\\registro\\instalacion.txt"), 14, TENUE).pack(anchor="w", pady=(x(14), 0))
        pie = tk.Frame(marco, bg=FONDO)
        pie.pack(side="bottom", fill="x")
        r = boton(pie, d("Reintentar", "Retry"), lambda: empezar(est["carpeta"], est["funciones"]), True)
        r.pack(side="right")
        boton(pie, d("Volver", "Back"), inicio).pack(side="right", padx=(0, x(10)))
        r.focus_set()

    def final():
        limpiar()
        v.protocol("WM_DELETE_WINDOW", v.destroy)
        base = est["carpeta"]
        texto(marco, d("Voxforma está instalado", "Voxforma is installed"), 24, peso="bold").pack(anchor="w", pady=(x(60), x(10)))
        texto(marco, d("Tienes un acceso directo en el escritorio.", "There is a shortcut on your desktop.") if est.get("acceso") else
              d(f"La próxima vez, ábrelo con «Abrir Voxforma» en {base}.", f"Next time, open it with “Open Voxforma” in {base}."), 15).pack(anchor="w")
        if ORIGEN != base:
            texto(marco, d("Ya puedes borrar la carpeta y el .zip que descargaste.", "You can now delete the folder and the .zip you downloaded."), 15, TENUE).pack(anchor="w", pady=(x(8), 0))
        pie = tk.Frame(marco, bg=FONDO)
        pie.pack(side="bottom", fill="x")
        r = boton(pie, d("Abrir Voxforma", "Open Voxforma"), lambda: (abrir(base), v.destroy()), True)
        r.pack(side="right")
        r.focus_set()

    inicio()
    v.mainloop()


def despierto(si):
    """Que Windows no se suspenda a mitad de la descarga."""
    if WINDOWS:
        import ctypes
        ctypes.windll.kernel32.SetThreadExecutionState(0x80000000 | (1 if si else 0))


if __name__ == "__main__":
    if "--consola" in sys.argv:         # sin ventana: instalar.py --consola [carpeta] [--sin-inventar] [--sin-clonar] [--sin-convertir] [--sin-separar] [--sin-entrenar]
        resto = [a for a in sys.argv[1:] if not a.startswith("--")]
        obra = Instalacion(Path(resto[0]).resolve() if resto else carpeta_propuesta(), [f for f in FUNCIONES if "--sin-" + f not in sys.argv])
        try:
            obra.todo()
        except Fallo as f:
            sys.exit(str(f))
    else:
        ventana()
