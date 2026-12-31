# Voxforma

[English](README.md) | **Español**

Crea, copia, cambia, separa y entrena voces en tu propia PC con Windows. Una sola ventana, sin cuentas ni suscripciones, y sin internet una vez instalado: tus audios no salen de tu equipo.

![Voxforma](docs/captura.png)

## Qué hace

| Pestaña | Para qué sirve |
|---|---|
| **Inventar** | Crea una voz a partir de una descripción («mujer joven, voz grave») y le hace decir un texto. La voz se puede guardar para usarla en Clonar. |
| **Clonar** | Copia la voz de un audio de 5 a 15 segundos y le hace decir un texto. No hace falta entrenar. Puede escribir solo lo que dice la muestra (la primera vez descarga 1,6 GB). |
| **Convertir** | Cambia la voz de una grabación por una de las voces RVC. Si es una canción, aparta la voz, la cambia y la vuelve a mezclar con la música; los coros se pueden dejar como en la original. Los formantes hacen la voz más femenina o más masculina sin cambiar las notas. |
| **Separar** | Divide un audio en voz y música; en voz principal, coros y música; o en voz, batería, bajo y resto. También saca una pista por cada persona que habla (seguida, o con silencios para que cuadre con el original), y quita eco o ruido. En cada pista se pueden cortar trozos y recuperarlos después. Cada pista tiene su propio volumen. |
| **Entrenar** | Crea una voz RVC nueva con audios de una persona. Antes los limpia solo: quita música, eco y ruido si los hay, recorta silencios y aparta a otras personas que hablen. Se puede escuchar cada voz encontrada, elegir y cortar a mano lo que sobre. |

En Inventar y Clonar, el resultado se puede pasar además por una voz RVC. Todos los audios aparecen en «Tus audios», con descarga en WAV o MP3, una línea de tiempo para saltar a cualquier punto y lo que tardó cada uno en hacerse.
En Ajustes están el idioma (español, inglés, portugués, francés, alemán, italiano, indonesio, ruso o hindi), 19 temas, el fondo negro puro, el tamaño del texto, cómo se abre, el aviso con sonido, qué funciones están instaladas, cuándo soltar la tarjeta gráfica, tener Voxforma siempre listo en segundo plano y el botón para donar.

## Qué necesitas

| | |
|---|---|
| **Sistema** | Windows 10 u 11 de 64 bits |
| **Tarjeta gráfica** | NVIDIA GTX 16, RTX 20 o más nueva, mejor con 8 GB de memoria o más, con el controlador actualizado. Con una GTX 10 o anterior, o sin tarjeta NVIDIA, también funciona, pero usa el procesador y es mucho más lento: en una PC con una GTX 1060, un audio de 4 segundos tardó algo más de un minuto y entrenar con 4 minutos de audio, unas 4 horas |
| **Espacio libre** | Unos 20 GB durante la instalación con todo. Puedes elegir qué funciones instalar: sin Inventar ni Clonar bastan unos 12 GB |
| **Internet** | Solo para instalar: baja unos 14 GB |
| **Navegador** | Edge (ya viene con Windows) o Chrome, para mostrar la ventana |

No hace falta instalar Python, Applio, Qwen3-TTS ni Ultimate Vocal Remover.

## Instalar

1. [Descarga el `.zip`](https://github.com/dcreature-tech/Voxforma/archive/refs/heads/main.zip) (o botón verde **Code** y **Download ZIP**) y descomprímelo entero: clic derecho, **Extraer todo**.
2. Abre **Instalar - Install.bat**. Si Windows avisa de que no conoce el programa, pulsa **Más información** y **Ejecutar de todas formas**.
3. Elige la carpeta, marca las funciones que quieras y pulsa **Instalar**. Con todo, baja unos 14 GB. Si se corta, vuelve a abrirlo y sigue donde iba.

El programa se abre en el idioma de tu sistema si es uno de sus nueve, y si no, en inglés. El instalador, la terminal y estas guías están en español e inglés.

Al terminar queda un acceso directo en el escritorio. Para poner una versión nueva, haz lo mismo sobre la misma carpeta: solo baja lo que falte y no toca tus voces ni tus audios. Para quitarlo, borra la carpeta.

## Primeros pasos

- **Inventar una voz:** describe la voz, escribe el texto y genera. Si te gusta, guárdala para usarla en Clonar.
- **Clonar una voz:** pon un audio limpio de 5 a 15 segundos, escribe lo que se dice en él y el texto nuevo.
- **Cambiar la voz de una canción:** en Convertir, añade una voz RVC (`.zip`, o el `.pth` con su `.index`), suelta la canción y marca que tiene música. Voxforma no trae ninguna voz RVC: usa las tuyas o crea una en Entrenar.
- **Separar:** suelta el audio o video y elige qué quieres sacar.
- **Entrenar una voz:** suelta grabaciones de una persona, mejor 10 minutos o más. Voxforma las limpia, te deja escuchar y cortar lo que sobre, y luego entrena. Al nombre se le añaden las épocas, por ejemplo `Ana_200e`. El audio ya limpio se guarda junto a la voz, así que luego puedes reutilizarlo para entrenar a otro nivel. Si compartes la carpeta de una voz, quita antes `audio de entrenamiento.flac`.

El primer audio de cada sesión tarda más, porque hay que cargar el modelo en la tarjeta. En una RTX 5060 de portátil, clonar un texto corto tarda alrededor de minuto y medio, y cambiar la voz de una canción, alrededor de un minuto.

## Cómo funciona

```
                    ventana (web/)     terminal (voxforma.py)     pedidos/
                           \                    |                    /
                            servidor.py (solo en 127.0.0.1:7870)
                           /          |             |            \
                  motor_qwen     motor_rvc     motor_uvr     motor_entrenar
              inventar, clonar   convertir      separar     preparar, entrenar
```

En una canción, el camino es: apartar la voz de la música, apartar los coros, cambiar la voz principal, ajustar los formantes si lo pediste y volver a mezclarlo todo con el volumen original.

El servidor hace un trabajo a la vez y solo tiene un modelo en la tarjeta, para que quepa en 8 GB. Solo acepta conexiones de tu propia PC.

## Desde la terminal

Todo lo que hace la ventana se puede hacer también con órdenes:

```
voxforma clonar "Buenos días" -r muestra.mp3
voxforma convertir cancion.mp3 -v "Nombre de la voz" --musica
voxforma separar cancion.mp3 --sacar pistas
```

Guía completa: [librerias/guia_es.md](librerias/guia_es.md).

## Si algo falla

- **Windows no deja abrir el instalador:** no está firmado. Pulsa **Más información** y **Ejecutar de todas formas**.
- **Liberar espacio:** en Ajustes, «Funciones instaladas», quita las que no uses. Se borran sus modelos y desaparece su pestaña; tus voces y audios se quedan. Con **Añadir** vuelven cuando quieras.
- **«Es antigua»:** tu tarjeta es anterior a las GTX 16 y RTX 20, y PyTorch ya no la admite. Voxforma funciona, pero usa el procesador en su lugar y es mucho más lento.
- **Una voz RVC pide descargar un archivo:** unas pocas voces se entrenaron con otro modelo (378 MB). Se baja solo la primera vez que usas una de ellas.
- **La descarga se corta:** abre otra vez **Instalar - Install.bat**. Sigue donde iba.
- **«No encuentro una tarjeta NVIDIA»:** instala el controlador desde nvidia.com y vuelve a intentarlo.
- **Falta memoria de la tarjeta:** cierra juegos y otros programas que la usen.
- **La voz de una canción no se entiende:** baja el parecido a la voz elegida, o separa los coros.
- **Otra cosa:** [abre un aviso](https://github.com/dcreature-tech/Voxforma/issues) contando qué hacías y adjunta el archivo de la carpeta `registro` (`instalacion.txt` si fue al instalar). Míralo antes: puede contener nombres de tus carpetas y audios.

Inventar, sin Clonar instalado, solo admite textos de hasta 600 caracteres.

## Límites

No cambia la voz en vivo, no separa a dos personas que hablan a la vez y los textos hablados salen en español, inglés, portugués, francés, italiano, alemán, japonés, coreano, chino y ruso. Está pensado para tarjetas NVIDIA de 8 GB.

## Uso responsable

Usa solo voces de personas que te hayan dado permiso y di cuándo un audio está hecho con IA. No lo uses para engañar ni para hacerte pasar por nadie.

## Créditos

Voxforma se apoya en el trabajo de otros: Qwen3-TTS, Applio y RVC, Ultimate Vocal Remover, Demucs, WeSpeaker y más. La lista completa y sus licencias están en [TERCEROS.md](TERCEROS.md).

## Licencia

Voxforma es de Dcreature y se publica con la licencia MIT ([LICENSE](LICENSE)): puedes usarlo, modificarlo y compartirlo si mantienes ese aviso. Las partes de otros autores conservan la suya ([TERCEROS.md](TERCEROS.md)).

¿Quieres modificarlo? En [librerias/leeme_es.md](librerias/leeme_es.md) está explicado cada archivo. Si te sirve, puedes [apoyar el proyecto](https://www.paypal.com/ncp/payment/D6A9HJA2HRBJ2).
