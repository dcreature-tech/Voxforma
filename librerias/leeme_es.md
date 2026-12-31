# Voxforma

Programa para Windows que crea, copia, cambia, separa y entrena voces. Todo se hace en la propia PC, con su tarjeta gráfica y sin internet.
Une en una sola ventana lo que hacían Qwen3-TTS, Applio (RVC) y Ultimate Vocal Remover. No necesita tener instalado ninguno de los tres.

## Instalar

Hace falta Windows 10 u 11 de 64 bits, una tarjeta gráfica **NVIDIA** GTX 16, RTX 20 o más nueva (mejor con 8 GB o más), unos 20 GB libres (menos si no instalas todo) e internet solo para instalar. Con una tarjeta más antigua, o sin NVIDIA, usa el procesador: debería funcionar, pero será mucho más lento.

1. Descarga el `.zip` de Voxforma (botón verde **Code** y luego **Download ZIP**) y descomprímelo entero.
2. Abre **Instalar - Install.bat**. Si Windows avisa de que no conoce el programa, pulsa **Más información** y **Ejecutar de todas formas**.
3. Elige la carpeta, marca las funciones que quieras y pulsa **Instalar**. Con todo, baja unos 14 GB. Si se corta, vuelve a abrirlo y sigue donde iba.

Al terminar queda un acceso directo en el escritorio. Para poner una versión nueva, haz lo mismo sobre la misma carpeta: solo baja lo que falte y no toca tus voces ni tus audios. Para quitarlo, borra la carpeta.

## Qué hace

| Pestaña | Para qué sirve |
|---|---|
| **Inventar** | Crea una voz a partir de una descripción («mujer joven, voz grave») y le hace decir un texto. La voz se puede guardar para usarla en Clonar. |
| **Clonar** | Copia la voz de un audio de 5 a 15 segundos y le hace decir un texto. No hace falta entrenar. Puede escribir solo lo que dice la muestra (la primera vez descarga 1,6 GB). |
| **Convertir** | Cambia la voz de una grabación por una de las voces RVC. Si es una canción, aparta la voz, la cambia y la vuelve a mezclar con la música; los coros se pueden dejar como en la original. Los formantes hacen la voz más femenina o más masculina sin cambiar las notas. |
| **Separar** | Divide un audio en voz y música; en voz principal, coros y música; o en voz, batería, bajo y resto. También saca una pista por cada persona que habla (seguida, o con silencios para que cuadre con el original), y quita eco o ruido. En cada pista se pueden cortar trozos y recuperarlos después. Cada pista tiene su propio volumen. |
| **Entrenar** | Crea una voz RVC nueva con audios de una persona. Antes los limpia solo: quita música, eco y ruido si los hay, recorta silencios y aparta a otras personas que hablen. Se puede escuchar cada voz encontrada, elegir y cortar a mano lo que sobre. |

En Inventar y Clonar, el resultado se puede pasar además por una voz RVC. Todos los audios aparecen en «Tus audios», con descarga en WAV o MP3, una línea de tiempo para saltar a cualquier punto y lo que tardó cada uno en hacerse.
En Ajustes están el idioma (español, inglés, portugués, francés, alemán, italiano, indonesio, ruso o hindi), 19 temas, el fondo negro puro, el tamaño del texto, cómo se abre, el aviso con sonido, qué funciones están instaladas (se pueden quitar para liberar espacio y volver a añadir ahí mismo), cuándo soltar la tarjeta gráfica, tener Voxforma siempre listo en segundo plano y el botón para donar.

**Límites:** no cambia la voz en vivo, no separa a dos personas que hablan a la vez y los textos hablados salen en español, inglés, portugués, francés, italiano, alemán, japonés, coreano, chino y ruso. Está pensado para tarjetas NVIDIA de 8 GB.

Cómo usarlo desde la terminal, o dejándole pedidos en una carpeta: ver `TERMINAL.md`.

## Qué hay en cada carpeta

- `voces RVC`: las voces para Convertir, una carpeta por voz (`.pth` y su `.index`). Las que entrenas aquí llevan también `audio de entrenamiento.flac`, el audio ya limpio, para poder reutilizarlo. Quítalo antes de compartir la carpeta.
- `voces`: las voces guardadas para Clonar.
- `salidas`: los audios hechos. En `salidas/datos` está la ficha de cada uno.
- `pedidos`: el buzón. `registro`: los mensajes de cada motor, para buscar fallos. `temporales`: se vacía al arrancar, menos el último audio preparado para entrenar.
- `modelos`: los modelos de IA. `python`: el Python propio. `ajustes.json`: lo elegido en Ajustes. `config.json`: el puerto y el enlace para donar.

## Cómo está hecho (para quien vaya a modificarlo)

- `servidor.py`: el servidor (FastAPI, solo en `127.0.0.1:7870`). Recibe los pedidos, hace un trabajo a la vez y guarda los resultados. La ventana es Edge o Chrome en modo aplicación.
- `web/`: la ventana, en JavaScript sin librerías. `ingles.js` y la carpeta `idiomas` traducen los textos: la clave es el texto en español. Un texto nuevo se escribe en español con `T('...')` y se añade en cada uno; lo que falte en alguno sale en inglés.
- `voxforma.py`: la terminal. Habla con el servidor. Sus textos en inglés están en `motores/ingles_terminal.py`.
- `motores/`: cada motor es un proceso aparte que recibe órdenes por la entrada, una línea JSON por orden (`comun.py`).
  - `motor_qwen.py`: inventar y clonar (Qwen3-TTS 1.7B).
  - `motor_rvc.py`: cambiar la voz (RVC, con el código de Applio en `modelos/conversion`).
  - `formantes.py`: hace la voz más femenina o más masculina después de convertirla, sin tocar las notas.
  - `motor_uvr.py`: separar (MDX-Net, VR, Demucs y Mel-Band RoFormer para los coros). `onnx_torch.py` ejecuta los MDX en la tarjeta gráfica.
  - `motor_entrenar.py`: preparar audio y entrenar. `hablantes.py` distingue a las personas (huellas de WeSpeaker); también lo usa Separar.
- `librerias/`: código de otros que hace falta, y las guías en los dos idiomas. `LEEME.md` y `TERMINAL.md` se copian de ahí al arrancar: hay que editar los de `librerias`.

Cosas que conviene saber antes de tocar algo:

- Con 8 GB solo cabe un motor en la tarjeta. `dejar_solo()` descarga los demás antes de usar uno.
- Si `servidor.py` cambia mientras Voxforma está abierto, se reinicia con el botón de recargar o al llegar un pedido al buzón, siempre que no esté trabajando. Los cambios en `web/` se ven al recargar.
- En Windows, importar numpy o torch mientras otro hilo espera en la entrada bloquea el proceso. Por eso `comun.py` mira la entrada sin quedarse esperando.
- `torch.backends.cudnn.benchmark = True` dejó colgado el entrenamiento en una RTX 5060: no activarlo.
- Windows no deja reemplazar un archivo que alguien está leyendo: usar `reemplazar()`.
- El entrenamiento no usa el de Applio: aparta fragmentos que nunca entrena, mide con ellos y guarda el mejor punto, no el último.
- `motores/funciones.py` sabe qué funciones están instaladas (`funciones.json`) y qué archivos usa cada una. Un modelo nuevo se apunta en `piezas.json` con `para` y las funciones que lo necesitan.
- `motores/instalar.py` es el instalador (ventana de tkinter). Lo que descarga está en `motores/piezas.json`, con la dirección, el tamaño y la huella SHA-256 de cada archivo.

## Uso responsable

Usa solo voces de personas que te hayan dado permiso y di cuándo un audio está hecho con IA. No lo uses para engañar ni para hacerte pasar por nadie.

## Créditos

Voxforma se apoya en el trabajo de otros: Qwen3-TTS, Applio y RVC, Ultimate Vocal Remover, Demucs, WeSpeaker y más. La lista completa y sus licencias están en `TERCEROS.md`.

## Licencia

Voxforma es de Dcreature y se publica con la licencia MIT (`LICENSE`): puedes usarlo, modificarlo y compartirlo si mantienes ese aviso. Las partes de otros autores conservan la suya (`TERCEROS.md`).
