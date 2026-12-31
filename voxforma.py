"""Voxforma desde la terminal. Hace lo mismo que la ventana, porque habla con el mismo servidor; si esta cerrado, lo enciende sin ventana."""
import argparse, json, os, re, shutil, subprocess, sys, time, unicodedata, urllib.error, urllib.request
from pathlib import Path
from motores import ingles_terminal as EN
from motores.idioma import idioma_en_uso

BASE = Path(__file__).resolve().parent
PUERTO = int(json.loads((BASE / "config.json").read_text(encoding="utf-8-sig")).get("puerto", 7870))
RAIZ = f"http://127.0.0.1:{PUERTO}"
WINDOWS = os.name == "nt"
WEB = urllib.request.build_opener(urllib.request.ProxyHandler({}))
IDIOMAS = {"es": "Spanish", "en": "English", "pt": "Portuguese", "fr": "French", "it": "Italian", "de": "German", "ja": "Japanese", "ko": "Korean",
           "zh": "Chinese", "ru": "Russian", "auto": "Auto"}
ID = r"\d{8}_\d{6}_[0-9a-f]{4}"
for s in (sys.stdout, sys.stderr):
    if s:
        s.reconfigure(encoding="utf-8", errors="replace")


# ---------------------------------------------------------------- idioma
ELEGIDO = idioma_en_uso(BASE)
IDIOMA = "es" if ELEGIDO == "es" else "en"      # la terminal solo habla espanol e ingles
CLAVES = {}          # traducciones de la ventana: se leen de web/ingles.js solo si hacen falta
PATRONES = []


def leer_ventana():
    js = (BASE / "web" / "ingles.js").read_text(encoding="utf-8")
    sueltas, patrones = js.split("const EN_PATRONES", 1)
    limpio = lambda x: re.sub(r"\\(.)", r"\1", x)
    CLAVES.update({limpio(a): limpio(b) for a, b in re.findall(r"'((?:[^'\\]|\\.)*)':\s*'((?:[^'\\]|\\.)*)'", sueltas)})
    PATRONES.extend((re.compile(a), limpio(b)) for a, b in re.findall(r"\[/(.+)/, '((?:[^'\\]|\\.)*)'\]", patrones))


def t(texto, **datos):
    """El texto en el idioma elegido. Con datos, rellena las {llaves}."""
    if IDIOMA == "en" and texto:
        if not CLAVES:
            leer_ventana()
        nuevo = EN.TEXTOS.get(texto) or CLAVES.get(texto)
        if nuevo is None:
            for p, cambio in PATRONES:
                m = p.match(texto)
                if m:
                    nuevo = re.sub(r"\$(\d)", lambda x: t(m[int(x[1])]), cambio)
                    break
        texto = nuevo or texto
    return re.sub(r"\{(\w+)\}", lambda m: str(datos.get(m[1], m[0])), texto) if datos else texto


def cambio(tabla):
    """De la otra lengua a la que se esta usando."""
    return {v: k for k, v in tabla.items()} if IDIOMA == "es" else tabla


def al_espanol(tabla, x):
    """Los valores se entienden en los dos idiomas; por dentro siempre van en espanol."""
    return next((k for k, v in tabla.items() if v == x), x)


def mostrar(tabla, x):
    return tabla.get(x, x) if IDIOMA == "en" else x


class Fallo(Exception):
    pass


class Apagado(Exception):
    pass


# ---------------------------------------------------------------- hablar con el servidor
def api(ruta, datos=None, metodo=None, cuerpo=None, cabeceras=None, crudo=False):
    if datos is not None:
        cuerpo, cabeceras = json.dumps(datos).encode(), {"Content-Type": "application/json"}
    pedido = urllib.request.Request(f"{RAIZ}/api/{ruta}", data=cuerpo, headers=cabeceras or {}, method=metodo or ("POST" if cuerpo is not None else "GET"))
    try:
        with WEB.open(pedido, timeout=600) as r:
            return r.read() if crudo else json.load(r)
    except urllib.error.HTTPError as e:
        dicho = e.read().decode("utf-8", "replace")
        try:
            dicho = json.loads(dicho).get("error") or dicho
        except ValueError:
            pass
        raise Fallo(t(dicho) if dicho else t("Voxforma respondió con el error {n}.", n=e.code))
    except urllib.error.URLError as e:
        raise Apagado(str(e.reason))
    except OSError as e:
        raise Apagado(str(e))


def lanzar(*extra):
    exe = BASE / "python" / "pythonw.exe"
    nada = subprocess.DEVNULL
    subprocess.Popen([str(exe) if exe.is_file() else sys.executable, str(BASE / "servidor.py"), "--registro", *extra], cwd=str(BASE), stdin=nada, stdout=nada, stderr=nada,
                     **({"creationflags": 0x08000000 | 0x00000200} if WINDOWS else {"start_new_session": True}))


def esperar_servidor(distinta=None):
    for _ in range(240):
        try:
            e = api("estado")
            if e["version"] != distinta:
                return e
        except Apagado:
            pass
        time.sleep(0.25)
    raise Fallo(t("Voxforma no arrancó. El detalle está en la carpeta registro, archivo voxforma.txt."))


def conectar():
    try:
        e = api("estado")
    except Apagado:
        contar(t("Encendiendo Voxforma"))
        lanzar("--sin-ventana")
        return esperar_servidor()
    if not e["trabajo"] and not os.environ.get("VOXFORMA_BUZON") and e["version"] != str((BASE / "servidor.py").stat().st_mtime_ns):
        if api("recargar", metodo="POST", cuerpo=b"").get("reinicia"):       # se actualizo mientras estaba abierto
            return esperar_servidor(e["version"])
    return e


# ---------------------------------------------------------------- mensajes
opciones = argparse.Namespace(json=False)
ultimo_aviso = ""


def contar(texto):
    """El progreso va por la salida de errores, para que la normal traiga solo el resultado."""
    global ultimo_aviso
    if texto != ultimo_aviso and not opciones.json and sys.stderr:
        print(texto, file=sys.stderr, flush=True)
    ultimo_aviso = texto


def reloj(s):
    return f"{int(s) // 60}:{int(s) % 60:02d}"


def describir(w):
    p = [t("Audio {a} de {b}. ", a=w["audio"][0], b=w["audio"][1]) if w.get("audio") else "", t("Paso {a} de {b}. ", a=w["paso"][0], b=w["paso"][1]) if w.get("paso") else "",
         t("Versión {a} de {b}. ", a=w["version"][0], b=w["version"][1]) if w.get("version") else "", t(w["etapa"])]
    if w.get("total") and w["total"] > 1:
        p.append(f"{round(100 * (w.get('hecho') or 0) / w['total'] / 10) * 10} %")
    if w.get("quedan"):
        p.append(t("(quedan unos {n} min)", n=max(1, round(w["quedan"] / 60))))
    return " ".join(x.strip() for x in p if x)


suyo = {"ultimo": os.environ.get("VOXFORMA_ULTIMO") or ""}      # el ultimo audio de este mismo pedido o lista


def trabajar(ruta, datos):
    """Pide algo que tarda y espera a que termine. Si Voxforma esta ocupado, espera su turno."""
    while True:
        e = api("estado")
        if not e["trabajo"]:
            try:
                numero = api(ruta, datos)["trabajo"]
                break
            except Fallo:
                if not api("estado")["trabajo"]:
                    raise
        contar(t("Voxforma está ocupado con otra cosa; espero a que termine"))
        time.sleep(0.5)
    try:
        while True:
            e = api("trabajo/" + numero)         # solo el suyo: puede haber mas gente pidiendo cosas
            if e["listo"]:
                break
            if e["trabajo"]:
                contar(describir(e["trabajo"]))
            time.sleep(0.25)
    except KeyboardInterrupt:
        api("cancelar?numero=" + numero, metodo="POST", cuerpo=b"")
        raise Fallo(t("Cancelado."))
    if e["error"]:
        raise Fallo(t(e["error"]))
    if not e["resultados"] and (e["cancelado"] or ruta == "generar"):
        raise Fallo(t("Cancelado."))
    if e["resultados"]:
        suyo["ultimo"] = e["resultados"][-1]
    return e


# ---------------------------------------------------------------- encontrar cosas por su nombre
def llano(s):
    return "".join(c for c in unicodedata.normalize("NFD", s.lower()) if unicodedata.category(c) != "Mn").strip()


def buscar(lista, nombre, que):
    n = llano(nombre)
    for prueba in (lambda x: x["id"] == nombre or llano(x["nombre"]) == n, lambda x: llano(x["nombre"]).startswith(n), lambda x: n in llano(x["nombre"])):
        h = [x for x in lista if prueba(x)]
        if len(h) == 1:
            return h[0]
        if h:
            raise Fallo(t("«{n}» puede ser: {x}. Escribe el nombre completo.", n=nombre, x=", ".join(x["nombre"] for x in h)))
    raise Fallo(t(f"No encuentro {que} «{{n}}». Hay: {{x}}.", n=nombre, x=", ".join(x["nombre"] for x in lista) or t("ninguna")))


def resultado(cual):
    """Un audio ya hecho: su identificador, «ultimo», o el nombre del archivo que esta en salidas."""
    lista = api("resultados")
    if cual in ("ultimo", "último", "last"):
        if suyo["ultimo"]:
            return next((r for r in lista if r["id"] == suyo["ultimo"]), None), None
        if not lista:
            raise Fallo(t("Todavía no hay ningún audio hecho con Voxforma."))
        return lista[0], None
    for r in lista:
        if r["id"] == cual:
            return r, None
        for p in r.get("pistas") or [r]:
            if p["archivo"] in (Path(cual).name, Path(cual).name + ".wav"):
                return r, p.get("n")
    return None, None


def archivo(ruta):
    r = Path(ruta).expanduser()
    if not r.is_file():
        raise Fallo(t("No encuentro el archivo {x}", x=ruta))
    return r


def subir(ruta):
    r = archivo(ruta)
    marca = "voxforma" + os.urandom(12).hex()
    nombre = r.name.replace('"', "'")
    ini = f'--{marca}\r\nContent-Disposition: form-data; name="archivo"; filename="{nombre}"\r\nContent-Type: application/octet-stream\r\n\r\n'.encode()
    fin = f"\r\n--{marca}--\r\n".encode()

    def trozos():
        yield ini
        with open(r, "rb") as f:
            while b := f.read(1 << 20):
                yield b
        yield fin
    contar(t("Leyendo {n}", n=r.name))
    return api("audio", cuerpo=trozos(), cabeceras={"Content-Type": f"multipart/form-data; boundary={marca}", "Content-Length": str(len(ini) + r.stat().st_size + len(fin))})


def entrada(cual, pista=None):
    """Un archivo del disco o un audio ya hecho, listo para mandarlo a convertir o separar."""
    if not Path(cual).expanduser().is_file() or (BASE / "salidas") in Path(cual).resolve().parents:
        r, n = resultado(cual)
        if r:
            return {"resultado": r["id"], "pista": (pista or 1) - 1 if n is None else n, "nombre": r["titulo"][:60]}
    a = subir(cual)
    return {"audio": a["id"], "nombre": a["nombre"]}


def suelto(cual, pista=None):
    """Igual, pero como audio suelto (para clonar o entrenar)."""
    e = entrada(cual, pista)
    if "audio" in e:
        return {"id": e["audio"], "nombre": e["nombre"], "segundos": segundos(e["audio"])}
    return api("usar", {"resultado": e["resultado"], "pista": e["pista"]})


def segundos(id_):
    import wave
    with wave.open(str(BASE / "temporales" / f"{id_}.wav")) as w:
        return w.getnframes() / w.getframerate()


def leer_texto(a):
    if a.archivo:
        return archivo(a.archivo).read_text(encoding="utf-8-sig")
    if a.texto == "-":
        return sys.stdin.buffer.read().decode("utf-8-sig")
    if not a.texto:
        raise Fallo(t("Falta el texto que tiene que decir la voz."))
    return a.texto


def tono(a, obligatoria=False):
    if not a.voz:
        if obligatoria:
            raise Fallo(t("Falta la voz: usa -v NOMBRE. «voxforma voces» muestra las que hay."))
        return None
    return {"voz": buscar(api("applio"), a.voz, "la voz")["id"], "ajuste": a.octava or "igual", "semitonos": a.tono, "formantes": {None: 0, "mujer": 1, "hombre": -1}[a.formantes] * a.fuerza, "parecido": a.parecido / 100,
            "proteccion": 0.5 * a.suavidad / 100, "volumen": a.volumen / 100, "metodo": a.metodo, "limpiar": a.quitar_ruido, "dividir": a.por_partes, "autotune": a.afinar}


# ---------------------------------------------------------------- entregar
def fichas(ids):
    todos = {r["id"]: r for r in api("resultados")}
    return [todos[i] for i in ids if i in todos]


def entregar(rs, a):
    """Dice donde quedo cada audio y, si se pide, lo copia a otro sitio o lo pasa a MP3."""
    lista = []
    for r in rs:
        for p in r.get("pistas") or [r]:
            lista.append({"id": r["id"], "pista": p["n"] + 1 if "n" in p else None, "nombre": p["nombre"] if "n" in p else r["titulo"], "segundos": round(p["segundos"], 2), "tardo": r.get("tardo"),
                          "archivo": str(BASE / "salidas" / p["archivo"])})
    destino = getattr(a, "salida", None)
    if destino or getattr(a, "mp3", False):
        d = Path(destino).expanduser() if destino else BASE / "salidas"
        unico = d.suffix.lower() in (".wav", ".mp3")
        if unico and len(lista) > 1:
            raise Fallo(t("Salieron {n} audios: en -o pon una carpeta. Están guardados en {x}", n=len(lista), x=BASE / "salidas"))
        mp3 = a.mp3 or d.suffix.lower() == ".mp3"
        (d.parent if unico else d).mkdir(parents=True, exist_ok=True)
        for x in lista:
            final = d if unico else d / (Path(x["archivo"]).stem + (".mp3" if mp3 else ".wav"))
            if mp3:
                final = final.with_suffix(".mp3")
                final.write_bytes(api(f"resultados/{x['id']}/audio?formato=mp3&pista={(x['pista'] or 1) - 1}", crudo=True))
            elif final.resolve() != Path(x["archivo"]).resolve():
                shutil.copyfile(x["archivo"], final)
            x["copia"] = str(final.resolve())
    return {"audios": lista}, [f"{x.get('copia') or x['archivo']}  ({reloj(x['segundos'])})" + (t(", tardó {n}", n=reloj(x["tardo"])) if x["tardo"] else "") for x in lista]


# ---------------------------------------------------------------- ordenes
def o_inventar(a):
    p = {"tipo": "inventar", "texto": leer_texto(a), "descripcion": a.descripcion, "idioma": IDIOMAS[a.idioma], "versiones": a.versiones, "applio": tono(a)}
    ids = trabajar("generar", p)["resultados"]
    if a.guardar:
        api("voces", {"resultado": ids[0], "nombre": a.guardar})
    return entregar(fichas(ids), a)


def escribir(s, desde, hasta):
    fin = min(s["segundos"], hasta if hasta is not None else desde + 30)
    r = trabajar("escuchar", {"audio": s["id"], "inicio": desde, "fin": fin})
    if r["cancelado"]:
        raise Fallo(t("Cancelado."))
    return r["texto"]


def o_escribir(a):
    x = escribir(suelto(a.audio, a.pista), a.desde, a.hasta)
    return {"texto": x}, [x]


def o_clonar(a):
    if bool(a.referencia) == bool(a.guardada):
        raise Fallo(t("Di qué voz copiar: -r AUDIO, o -g NOMBRE para una voz guardada."))
    texto, applio = leer_texto(a), tono(a)
    if a.guardada:
        ref = {"voz": buscar(api("voces"), a.guardada, "la voz guardada")["id"]}
    else:
        s = suelto(a.referencia, a.pista)
        fin = min(s["segundos"], a.hasta if a.hasta is not None else a.desde + 12)
        ref = {"audio": s["id"], "nombre": s["nombre"], "inicio": a.desde, "fin": fin, "texto": escribir(s, a.desde, fin) if a.dice == "auto" else a.dice}
    return entregar(fichas(trabajar("generar", {"tipo": "clonar", "texto": texto, "idioma": IDIOMAS[a.idioma], "applio": applio, "referencia": ref})["resultados"]), a)


def varios(a, pedido):
    ids = []
    for n, x in enumerate(a.audio):
        if len(a.audio) > 1:
            contar(t("Archivo {a} de {b}: {x}", a=n + 1, b=len(a.audio), x=Path(x).name))
        ids += trabajar("generar", {**pedido, **entrada(x, a.pista)})["resultados"]
    return entregar(fichas(ids), a)


def o_convertir(a):
    return varios(a, {"tipo": "convertir", "applio": tono(a, True), "musica": a.musica, "coros": not a.cambiar_coros})


def o_separar(a):
    p = {"tipo": "separar", "tarea": a.sacar, "silencios": a.con_silencios}
    if a.modelo:
        p["modelo"] = buscar([m for m in api("separadores") if m["tarea"] == a.sacar], a.modelo, "el modelo")["id"]
    return varios(a, p)


def trozo(x):
    m = re.fullmatch(r"(?:(\d+):)?(?:(\d+):)?(\d+(?:[.,]\d+)?)-(?:(\d+):)?(?:(\d+):)?(\d+(?:[.,]\d+)?)", x)
    if not m:
        raise Fallo(t("No entiendo el trozo «{x}». Escríbelo así: 1:05-1:12", x=x))
    g, r = m.groups(), []
    for h, mi, s in (g[:3], g[3:]):
        h, mi = (h, mi) if mi else (0, h or 0)
        r.append(int(h) * 3600 + int(mi) * 60 + float(s.replace(",", ".")))
    if r[1] <= r[0]:
        raise Fallo(t("No entiendo el trozo «{x}». Escríbelo así: 1:05-1:12", x=x))
    return r


def o_cortar(a):
    cortes = [trozo(x) for x in a.trozos or []]
    if a.voz_del_audio:
        e = api("cortar", {"voz": a.voz_del_audio - 1, "cortes": cortes})
        return {"voz": a.voz_del_audio, **e["voces"][a.voz_del_audio - 1], "segundos_de_voz": e["util"]}, [t("{n} de voz lista para entrenar", n=reloj(e["util"]))]
    if not a.audio:
        raise Fallo(t("Di qué audio cortar, o qué voz del entrenamiento con --voz-del-audio N."))
    r, n = resultado(a.audio)
    if not r:
        raise Fallo(t("No encuentro el audio «{x}». «voxforma audios» muestra los que hay.", x=a.audio))
    n = a.pista - 1 if a.pista else n or 0
    api("cortar", {"resultado": r["id"], "pista": n, "cortes": cortes, "silencio": a.dejar_silencio})
    r = next(x for x in fichas([r["id"]]))
    return entregar([{**r, "pistas": [p for p in r["pistas"] if p["n"] == n]}], a)


def o_entrenar(a):
    if not a.nombre and not a.solo_preparar:
        raise Fallo(t("Ponle un nombre a la voz con -n NOMBRE."))
    if a.audio_de:
        r = api("reusar-audio", {"voz": buscar([v for v in api("applio") if v["audio"]], a.audio_de, "la voz")["id"]})
        e = trabajar("preparar-voz", {"audios": [{k: r[k] for k in ("id", "nombre", "segundos")}], "limpiar": False, "solo": False})["entreno"]
    elif a.audio:
        lista = [suelto(x) for x in a.audio]
        e = trabajar("preparar-voz", {"audios": [{k: x[k] for k in ("id", "nombre", "segundos")} for x in lista], "limpiar": not a.sin_limpiar, "solo": not a.todas_las_voces})["entreno"]
    else:
        e = api("estado")["entreno"]
    if not e or e["fase"] != "preparado":
        raise Fallo(t("Di con qué audios entrenar."))
    if a.voces:
        e = api("elegir-voces", {"voces": [v - 1 for v in a.voces], "entreno": e["id"]})
    datos = {"voces": [{"voz": n + 1, **v, "archivo": str(BASE / "temporales" / "entreno" / f"voz{n}.wav")} for n, v in enumerate(e.get("voces") or [])],
             "segundos_de_voz": round(e["util"], 1), "quitado": e["quitado"], "audio_preparado": str(BASE / "temporales" / "entreno" / e["archivo"])}
    lineas = [t("{n} de voz lista para entrenar", n=reloj(e["util"])) + (t("; quité {x}", x=", ".join(map(t, e["quitado"]))) if e["quitado"] else "")]
    if len(e.get("voces") or []) > 1:
        lineas += [f"  {t('Voz {n}', n=n + 1)}: {reloj(v['segundos'])}{t(' (se usa)') if v['usada'] else ''}  {datos['voces'][n]['archivo']}" for n, v in enumerate(e["voces"])]
    if a.solo_preparar:
        return datos, lineas + [t("Para seguir: voxforma entrenar -n NOMBRE") + (t(" (con --voces 1 2 cambias qué voces se usan)") if len(datos["voces"]) > 1 else "")]
    contar("\n".join(lineas))
    e = trabajar("entrenar", {"nombre": a.nombre, "calidad": a.calidad, "entreno": e["id"]})["entreno"]
    return {**datos, "voz": e["nombre"], "pasos": e["pasos"], "epocas": e["epocas"], "mejor_epoca": e["epoca"]}, [t("Dio {p} pasos, que equivalen a {n} épocas. Se guardó la {m}.", p=e["pasos"], n=e["epocas"], m=e["epoca"]), t('La voz «{n}» está lista. Úsala con: voxforma convertir AUDIO -v "{n}"', n=e["nombre"])]


def o_estado(a):
    e = api("estado")
    w = e["trabajo"]
    lineas = [describir(w) + t(" (lleva {n})", n=reloj(w["segundos"])) if w else t("Libre")]
    lineas += [t("Último error: {x}", x=t(e["error"]))] if e["error"] else []
    lineas += [t("Falta {x}.", x=t(x)) for x in e["faltan"]]
    lineas += [t("El otro servidor de Qwen3-TTS está abierto y ocupa la tarjeta gráfica.")] if e["otro_servidor"] else []
    return {k: e[k] for k in ("trabajo", "error", "faltan", "otro_servidor", "entreno")}, lineas


def o_voces(a):
    rvc, g = api("applio"), api("voces")
    return {"voces": [v["nombre"] for v in rvc], "guardadas": [v["nombre"] for v in g]}, \
        [t("Voces para convertir (-v):"), *(f"  {v['nombre']}" for v in rvc), t("Voces guardadas para clonar (-g):"), *(f"  {v['nombre']}" for v in g)]


def o_modelos(a):
    m = api("separadores")
    return {"modelos": m}, [f"{mostrar(EN.VALORES, x['tarea']):9}{x['nombre']}" for x in m]


def o_audios(a):
    rs = api("resultados")[:a.cuantos]
    datos, _ = entregar(rs, a)
    return datos, [f"{x['id']}{t(' pista {n}', n=x['pista']) if x['pista'] else ''}  {reloj(x['segundos'])}  {Path(x['archivo']).name}" for x in datos["audios"]] or [t("Todavía no hay audios.")]


def uno(cual):
    r, n = resultado(cual)
    if not r:
        raise Fallo(t("No encuentro el audio «{x}». «voxforma audios» muestra los que hay.", x=cual))
    return r


def o_copiar(a):
    if not a.salida and not a.mp3:
        raise Fallo(t("Di a dónde copiarlo con -o, o usa --mp3."))
    return entregar([uno(x) for x in a.audio], a)


def o_mezcla(a):
    r = uno(a.audio)
    if r["tipo"] == "separar":
        n = (a.pista or 1) - 1
        api("volumen-pista", {"resultado": r["id"], "pista": n, "volumen": a.db})
        datos, lineas = entregar(fichas([r["id"]]), a)
        return {"audios": datos["audios"][n:n + 1]}, lineas[n:n + 1]
    api("remezclar", {"resultado": r["id"], "volumen": a.db})
    datos, lineas = entregar(fichas([r["id"]]), a)
    return {"audios": datos["audios"][:1]}, lineas[:1]


def seguro(a, que):
    if a.si:
        return
    if opciones.json or not sys.stdin or not sys.stdin.isatty():
        raise Fallo(t("Esto borra {x} del todo. Para confirmarlo añade --si", x=que))
    if llano(input(t("¿Borrar {x} del todo? (s/n) ", x=que))) not in ("s", "si", "y", "yes"):
        raise Fallo(t("No borré nada."))


def o_borrar(a):
    r = uno(a.audio)
    seguro(a, t("«{x}»", x=r["titulo"][:60]))
    api(f"resultados/{r['id']}", metodo="DELETE")
    return {"borrado": r["id"]}, [t("Borrado.")]


def o_guardar_voz(a):
    r = uno(a.audio)
    if r["tipo"] not in ("inventar", "clonar"):
        raise Fallo(t("Solo se pueden guardar voces inventadas o clonadas."))
    api("voces", {"resultado": r["id"], "nombre": a.nombre})
    return {"guardada": a.nombre}, [t('Voz guardada. Úsala con: voxforma clonar TEXTO -g "{n}"', n=a.nombre)]


def o_borrar_voz(a):
    v = buscar(api("voces"), a.nombre, "la voz guardada")
    seguro(a, t("la voz guardada «{x}»", x=v["nombre"]))
    api(f"voces/{v['id']}", metodo="DELETE")
    return {"borrada": v["nombre"]}, [t("Borrada.")]


def o_funciones(a):
    f = api("funciones")
    peso = lambda b: f"{b / 1e9:.1f} GB" if b >= 1e9 else f"{b / 1e6:.0f} MB"
    return {"funciones": f}, [f"{mostrar(EN.ORDENES, x['id']):10}" + (t("No instalada") if not x["instalada"] else t("Libera {b}", b=peso(x["libera"])) if x["libera"] else t("No libera espacio")) for x in f]


def o_anadir_funcion(a):
    f = al_espanol(EN.ORDENES, a.funcion)
    api(f"funciones/{f}", metodo="POST")
    dicho = None
    while True:
        e = api("estado")
        x = e["descarga"]
        if not x:
            if f not in e["funciones"]:
                raise Fallo(t("Se canceló la descarga."))
            return {"funciones": e["funciones"]}, [t("La función «{x}» está lista.", x=mostrar(EN.ORDENES, f))]
        if x["error"]:
            raise Fallo(t(x["error"]))
        p = int(x["hecho"] / x["total"] * 10) * 10 if x["total"] else 0
        if p != dicho:
            contar(t("Descargando {n} %", n=p))
            dicho = p
        time.sleep(1)


def o_quitar_funcion(a):
    f = al_espanol(EN.ORDENES, a.funcion)
    seguro(a, t("la función «{x}» y los archivos que solo usa ella", x=mostrar(EN.ORDENES, f)))
    r = api(f"funciones/{f}", metodo="DELETE")
    return r, [t("Función quitada. Se liberaron {n} MB.", n=round(r["liberado"] / 1e6))]


def o_anadir_voz(a):
    marca = "voxforma" + os.urandom(12).hex()
    partes = b"".join(f'--{marca}\r\nContent-Disposition: form-data; name="archivos"; filename="{r.name}"\r\n\r\n'.encode() + r.read_bytes() + b"\r\n" for r in map(archivo, a.archivos))
    v = api("voces-rvc", cuerpo=partes + f"--{marca}--\r\n".encode(), cabeceras={"Content-Type": f"multipart/form-data; boundary={marca}"})["voces"]
    n = [x["nombre"] for x in api("applio") if x["id"] in v]
    return {"voces": n}, [t("Voz añadida: {n}", n=", ".join(n))]


def o_ajustes(a):
    global IDIOMA
    if a.cambios:
        d = {}
        for c in a.cambios:
            k, _, v = c.partition("=")
            k, v = al_espanol(EN.AJUSTES, k), al_espanol(EN.VALORES_AJUSTES, v.lower())
            v = {"si": True, "sí": True, "no": False}.get(v, v)
            d[k] = float(v) if isinstance(v, str) and re.fullmatch(r"\d+(\.\d+)?", v) else v
        r = api("ajustes", d)
        mal = [k for k, v in d.items() if k not in r or r[k] != v]
        if mal:
            raise Fallo(t("No es válido: {x}. «voxforma ajustes -h» muestra las opciones.", x=", ".join(mostrar(EN.AJUSTES, k) for k in mal)))
    r = api("ajustes")
    IDIOMA = "es" if r["idioma"] == "es" else "en"
    return {"ajustes": r}, [f"{mostrar(EN.AJUSTES, k)} = {t('sí') if v is True else t('no') if v is False else mostrar(EN.VALORES_AJUSTES, v)}" for k, v in r.items()]


def simple(ruta, dicho):
    def f(a):
        api(ruta, metodo="POST", cuerpo=b"")
        return {}, [t(dicho)]
    return f


def o_cerrar(a):
    api("cerrar", metodo="POST", cuerpo=b"")
    try:
        while not os.environ.get("VOXFORMA_BUZON"):
            time.sleep(0.2)
            api("estado")
    except Apagado:
        pass
    return {}, [t("Voxforma está cerrado.")]


def o_recargar(a):
    e = api("estado")
    if api("recargar", metodo="POST", cuerpo=b"").get("reinicia"):
        esperar_servidor(e["version"])
    return {"voces": len(api("applio")), "modelos": len(api("separadores"))}, [t("Todo al día.")]


def o_abrir(a):
    lanzar()
    return {}, [t("Abriendo la ventana de Voxforma.")]


def partir(linea):
    """Separa una linea en palabras respetando las comillas, sin comerse las \\ de las rutas de Windows."""
    import shlex
    s = shlex.shlex(linea, posix=True, punctuation_chars=False)
    s.whitespace_split, s.escape, s.commenters = True, "", ""
    return list(s)


def o_lote(a):
    ordenes = [partir(x) for x in archivo(a.lista).read_text(encoding="utf-8-sig").splitlines() if x.strip() and not x.strip().startswith("#")]
    hechas, lineas = [], []
    for n, o in enumerate(ordenes):
        contar(t("--- Orden {a} de {b}: {x}", a=n + 1, b=len(ordenes), x=" ".join(o)[:90]))
        try:
            b = leer(o)
            if b.orden == "lote":
                raise Fallo(t("Una lista no puede llamar a otra lista."))
            d, l = b.hacer(b)
            hechas.append({"ok": True, **d})
            lineas += l
        except (Fallo, SystemExit) as e:
            m = str(e) if isinstance(e, Fallo) else t("Orden mal escrita")
            hechas.append({"ok": False, "error": m})
            lineas.append(t("Falló la orden {n}: {x}", n=n + 1, x=m))
    return {"ordenes": hechas, "ok": all(h["ok"] for h in hechas)}, lineas


# ---------------------------------------------------------------- lectura de la linea
class Formato(argparse.HelpFormatter):
    def _get_help_string(self, x):
        d = x.default
        return x.help + (f" ({t('normal')}: {mostrar(EN.VALORES, d)})" if x.help and x.option_strings and d not in (None, False, "", argparse.SUPPRESS) else "")


DE_ARGPARSE = {"usage: ": "uso: ", "positional arguments": "lo que se escribe", "options": "opciones", "show this help message and exit": "mostrar esta ayuda"}
argparse._ = lambda x: DE_ARGPARSE.get(x, x) if IDIOMA == "es" else x
ERRORES = ((r"the following arguments are required: (.+)", "Falta {x}", "x"), (r"unrecognized arguments: (.+)", "No entiendo: {x}", "x"),
           (r"argument (?:ORDEN|COMMAND): invalid choice: '(.*?)'.*", "No existe la orden «{x}»", "x"), (r"argument .+?: «no» (.+?) \| (.*?) \| (.+)", "{o} no admite «{v}»; elige entre {x}", "ovx"),
           (r"argument (.+?): invalid \w+ value: '(.*)'", "{o} necesita un número, no «{v}»", "ov"), (r"argument (.+?): expected .*", "Falta el valor de {x}", "x"))


class Lector(argparse.ArgumentParser):
    """Cada opcion se declara en espanol y aqui se pasa al idioma que toque: nombre, valores y ayuda."""
    def add_argument(self, *nombres, **k):
        largo = next((n for n in nombres if n.startswith("--")), None)
        if largo:
            k.setdefault("dest", largo[2:].replace("-", "_"))
            nombres = [mostrar(EN.OPCIONES, n) for n in nombres]
        elif not nombres[0].startswith("-"):
            k.setdefault("metavar", nombres[0])
        if k.get("choices"):
            validos, tipo, nombre = tuple(k.pop("choices")), k.pop("type", str), "/".join(nombres)

            def valor(x):
                v = al_espanol(EN.VALORES, x)
                if v not in map(str, validos):
                    raise argparse.ArgumentTypeError(f"«no» {nombre} | {x} | {', '.join(mostrar(EN.VALORES, str(v)) for v in validos)}")
                return tipo(v)
            k.update(type=valor, metavar="{" + ",".join(mostrar(EN.VALORES, str(v)) for v in validos) + "}")
        elif "metavar" in k:
            k["metavar"] = t(k["metavar"])
        elif largo and k.get("action") is None:
            k["metavar"] = t("TEXTO")
        if k.get("help") not in (None, argparse.SUPPRESS) and nombres[0] != "-h":
            k["help"] = t(k["help"])
        return super().add_argument(*nombres, **k)

    def error(self, m):
        for patron, texto, letras in ERRORES:
            h = re.match(patron + "$", m)
            if h:
                m = t(texto, **dict(zip(letras, h.groups())))
                break
        raise Fallo(t("{m}. Ayuda: {p} -h", m=m, p=self.prog))


def leer(args):
    """Entiende las ordenes y opciones en cualquiera de los dos idiomas, aunque la ayuda solo ensene uno."""
    ordenes, opciones_ = cambio(EN.ORDENES), cambio(EN.OPCIONES)
    nuevos, falta = [], True
    for a in args:
        if a.startswith("--"):
            n, igual, v = a.partition("=")
            a = opciones_.get(n, n) + igual + v
        elif falta and not a.startswith("-"):
            a, falta = ordenes.get(a, a), False
        nuevos.append(a)
    return lector().parse_args(nuevos)


def lector():
    p = Lector(prog="voxforma", description=t("Voxforma desde la terminal. Los audios quedan en la carpeta salidas de Voxforma."),
               epilog=t("Donde se pide un AUDIO vale un archivo, «ultimo», o el identificador que da «voxforma audios». Cada orden explica sus opciones con: voxforma ORDEN -h"))
    p.add_argument("--json", action="store_true", help="responder en JSON, para otros programas")
    sub = p.add_subparsers(dest="orden", required=True, metavar=t("ORDEN"), parser_class=Lector)

    def orden(nombre, f, ayuda, *bloques):
        s = sub.add_parser(mostrar(EN.ORDENES, nombre), help=t(ayuda), description=t(ayuda), formatter_class=Formato)
        s.set_defaults(hacer=f, orden=nombre)
        s.add_argument("--json", action="store_true", default=argparse.SUPPRESS, help=argparse.SUPPRESS)
        for b in bloques:
            b(s)
        return s

    def salida(s):
        s.add_argument("-o", "--salida", metavar="RUTA", help="copiar también aquí: una carpeta, o un archivo .wav o .mp3")
        s.add_argument("--mp3", action="store_true", help="entregar en MP3")

    def texto(s):
        s.add_argument("texto", nargs="?", help="lo que tiene que decir; con - se lee de la entrada")
        s.add_argument("-a", "--archivo", metavar="TXT", help="leer el texto de un archivo")
        s.add_argument("-i", "--idioma", default=ELEGIDO if ELEGIDO in IDIOMAS else "en", choices=IDIOMAS, help="idioma del texto")

    def voz(s):
        s.add_argument("-v", "--voz", metavar="NOMBRE", help="voz a la que se cambia (ver «voxforma voces»)")
        s.add_argument("--octava", choices=("grave", "aguda"), help="llevar el tono a voz grave o aguda")
        s.add_argument("--tono", type=int, default=0, metavar="N", help="semitonos de más o de menos; no se usa con --musica")
        s.add_argument("--formantes", choices=("mujer", "hombre"), help="hacer la voz más femenina o más masculina sin cambiar las notas")
        s.add_argument("--fuerza", type=float, default=40, metavar="%", help="fuerza de los formantes, de 0 a 100")
        s.add_argument("--parecido", type=float, default=75, metavar="%", help="parecido a la voz elegida, de 0 a 100")
        s.add_argument("--suavidad", type=float, default=66, metavar="%", help="suavidad de consonantes, de 0 a 100")
        s.add_argument("--volumen", type=float, default=100, metavar="%", help="volumen parejo, de 0 a 100")
        s.add_argument("--metodo", default="rmvpe", choices=("rmvpe", "fcpe", "crepe"), help="detección del tono")
        s.add_argument("--quitar-ruido", action="store_true", help="quitar ruido de fondo")
        s.add_argument("--por-partes", action="store_true", help="para audios largos con silencios")
        s.add_argument("--afinar", action="store_true", help="afinar las notas, para canto")

    def pista(s):
        s.add_argument("--pista", type=int, metavar="N", help="qué pista usar si el audio ya hecho tiene varias")

    def audios(s):
        s.add_argument("audio", nargs="+", metavar="AUDIO")

    def audio(s):
        s.add_argument("audio", metavar="AUDIO")

    def si(s):
        s.add_argument("--si", action="store_true", help="confirmar sin preguntar")

    s = orden("inventar", o_inventar, "crear una voz a partir de una descripción", texto, voz, salida)
    s.add_argument("-d", "--descripcion", required=True, help="cómo suena la voz")
    s.add_argument("-n", "--versiones", type=int, default=1, choices=(1, 2, 3), help="cuántas voces distintas probar")
    s.add_argument("--guardar", metavar="NOMBRE", help="guardar la voz (la primera versión) para clonarla luego")
    s = orden("clonar", o_clonar, "decir un texto con la voz de un audio", texto, voz, pista, salida)
    s.add_argument("-r", "--referencia", metavar="AUDIO", help="audio con la voz que se copia")
    s.add_argument("-g", "--guardada", metavar="NOMBRE", help="usar una voz guardada")
    s.add_argument("--desde", type=float, default=0, metavar="SEG", help="dónde empieza el fragmento de muestra")
    s.add_argument("--hasta", type=float, metavar="SEG", help="dónde termina; si no se dice, 12 segundos después")
    s.add_argument("--dice", default="", metavar="TEXTO", help="lo que se oye en el fragmento; mejora mucho el parecido. Con «auto» lo escribe Voxforma")
    s = orden("escribir", o_escribir, "escribir lo que se dice en un audio (hasta 30 segundos)", audio, pista)
    s.add_argument("--desde", type=float, default=0, metavar="SEG", help="dónde empieza el fragmento")
    s.add_argument("--hasta", type=float, metavar="SEG", help="dónde termina; si no se dice, 30 segundos después")
    s = orden("convertir", o_convertir, "cambiar la voz de una grabación o canción", audios, voz, pista, salida)
    s.add_argument("--cambiar-coros", action="store_true", help="con --musica, cambiar también los coros; si no, se quedan como en la original")
    s.add_argument("-m", "--musica", action="store_true", help="es una canción: separa la voz, la cambia y la vuelve a mezclar")
    s = orden("separar", o_separar, "separar voz y música, instrumentos, eco o ruido", audios, pista, salida)
    s.add_argument("-s", "--sacar", default="voz", choices=("voz", "coros", "personas", "pistas", "eco", "ruido"), help="voz y música; voz principal, coros y música; una pista por persona; cuatro pistas; quitar eco o quitar ruido")
    s.add_argument("--con-silencios", action="store_true", help="con personas: cada voz en su momento, en silencio cuando hablan los demás")
    s.add_argument("--modelo", metavar="NOMBRE", help="modelo concreto (ver «voxforma modelos»)")
    s = orden("entrenar", o_entrenar, "crear una voz nueva con audios de alguien")
    s.add_argument("audio", nargs="*", metavar="AUDIO", help="sin audios, sigue con los últimos preparados")
    s.add_argument("-n", "--nombre", help="nombre de la voz")
    s.add_argument("-c", "--calidad", default="normal", choices=("rapida", "normal", "maxima"), help="nivel de entrenamiento")
    s.add_argument("--audio-de", metavar="VOZ", help="entrenar otra vez con el audio de una voz que ya entrenaste")
    s.add_argument("--sin-limpiar", action="store_true", help="no buscar música, ruido ni eco")
    s.add_argument("--todas-las-voces", action="store_true", help="no quitar a las otras personas que hablen en el audio")
    s.add_argument("--voces", type=int, nargs="+", metavar="N", help="qué voces del audio usar, si no es la que más habla")
    s.add_argument("--solo-preparar", action="store_true", help="limpiar y recortar el audio, sin entrenar todavía")
    s = orden("cortar", o_cortar, "quitar trozos de una pista separada, o de una voz del audio para entrenar", pista, salida)
    s.add_argument("audio", nargs="?", metavar="AUDIO")
    s.add_argument("--voz-del-audio", type=int, metavar="N", help="cortar esa voz del audio preparado para entrenar, en vez de una pista")
    s.add_argument("-t", "--trozos", nargs="+", metavar="DE-A", help="lo que se quita, por ejemplo 1:05-1:12 o 65,5-72; sin esto, se recupera el audio entero")
    s.add_argument("--dejar-silencio", action="store_true", help="dejar silencio en lugar de juntar lo que queda")
    orden("terminar", simple("terminar", "El entrenamiento terminará y guardará la voz."), "acabar ya el entrenamiento y guardar la voz")
    orden("cancelar", simple("cancelar", "Cancelado."), "cancelar lo que esté haciendo")
    orden("estado", o_estado, "qué está haciendo Voxforma")
    orden("voces", o_voces, "voces disponibles")
    orden("anadir-voz", o_anadir_voz, "añadir una voz RVC descargada").add_argument("archivos", nargs="+", help="el .zip, o el .pth con su .index")
    orden("guardar-voz", o_guardar_voz, "guardar la voz de un audio inventado o clonado", audio).add_argument("nombre")
    orden("borrar-voz", o_borrar_voz, "borrar una voz guardada", si).add_argument("nombre")
    orden("modelos", o_modelos, "modelos para separar")
    orden("audios", o_audios, "últimos audios hechos").add_argument("cuantos", nargs="?", type=int, default=15)
    orden("copiar", o_copiar, "copiar audios ya hechos a otra carpeta o pasarlos a MP3", audios, salida)
    orden("mezcla", o_mezcla, "cambiar el volumen de la voz en una canción convertida, o el de una pista separada", audio, pista, salida).add_argument("db", type=float, help="de -12 a 12")
    orden("borrar", o_borrar, "borrar un audio", audio, si)
    orden("ajustes", o_ajustes, "ver o cambiar los ajustes").add_argument("cambios", nargs="*", metavar="AJUSTE=VALOR",
          help="idioma=es|en|pt|fr|de|it|id|ru|hi, tema=oscuro|claro|sistema|oceano|ciruela|original|miaupuchino|manzana|lavanda|crepusculo|norteno|daiquiri|tako|turquesa|marea|yinyang|yotsuba|tokyo|monocromo, negro=si|no, texto=0.85|1|1.15|1.3, ventana=maximizada|normal, sonido=si|no, soltar=2|10|30, fondo=si|no")
    orden("soltar-gpu", simple("soltar-gpu", "La tarjeta gráfica está libre."), "liberar la tarjeta gráfica")
    orden("recargar", o_recargar, "volver a mirar voces y modelos")
    orden("abrir", o_abrir, "abrir la ventana")
    orden("funciones", o_funciones, "funciones instaladas y cuánto espacio libera quitar cada una")
    orden("quitar-funcion", o_quitar_funcion, "quitar una función para liberar espacio", si).add_argument("funcion", choices=("inventar", "clonar", "convertir", "separar", "entrenar"))
    orden("anadir-funcion", o_anadir_funcion, "descargar y volver a poner una función que falta").add_argument("funcion", choices=("inventar", "clonar", "convertir", "separar", "entrenar"))
    orden("cerrar", o_cerrar, "apagar Voxforma del todo")
    orden("lote", o_lote, "hacer varias órdenes seguidas").add_argument("lista", help="archivo de texto con una orden por línea, sin la palabra voxforma")
    return p


def principal():
    args = sys.argv[1:]
    opciones.json = "--json" in args
    codigo = 0
    try:
        a = leer(args)
        opciones.json = a.json
        try:
            if a.orden == "cerrar":
                api("estado")
            elif a.orden != "abrir":
                conectar()
            datos, lineas = a.hacer(a)
        except Apagado:
            if a.orden != "cerrar":
                raise Fallo(t("Voxforma se cerró antes de terminar."))
            datos, lineas = {}, [t("Voxforma ya estaba cerrado.")]
        datos = {"ok": True, **datos}
        codigo = 0 if datos["ok"] else 1
    except Fallo as e:
        datos, lineas, codigo = {"ok": False, "error": str(e)}, None, 1
    except KeyboardInterrupt:
        datos, lineas, codigo = {"ok": False, "error": t("Interrumpido.")}, None, 130
    if opciones.json:
        print(json.dumps(datos, ensure_ascii=False, indent=1))
    elif lineas is None:
        print(datos["error"], file=sys.stderr)
    else:
        print("\n".join(lineas))
    return codigo


if __name__ == "__main__":
    sys.exit(principal())
