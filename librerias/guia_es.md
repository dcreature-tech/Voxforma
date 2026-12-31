# Voxforma desde la terminal

Qué es Voxforma y cómo está hecho: ver `LEEME.md`.
Todo lo que hace la ventana se puede hacer con `C:\Voxforma\voxforma ORDEN` (si lo instalaste en otra carpeta, cambia `C:\Voxforma` por la tuya aquí y más abajo). Si Voxforma está cerrado, se enciende solo y sin ventana.
Ayuda: `voxforma -h` y `voxforma ORDEN -h`. Los audios quedan en `C:\Voxforma\salidas`.

```
voxforma inventar "Hola a todos" -d "mujer joven, alegre" --guardar "Ana"
voxforma clonar "Buenos días" -r muestra.mp3 --desde 2 --hasta 12 --dice "lo que se oye ahí"
voxforma clonar "Buenos días" -g "Ana"
voxforma convertir cancion.mp3 -v "Nombre de la voz" --musica -o C:\Musica\version.mp3
voxforma convertir ultimo -v "Nombre de la voz" --octava aguda      (o --formantes mujer|hombre --fuerza 40)
voxforma separar cancion.mp3 --sacar pistas      (o personas, coros, voz, eco, ruido)
voxforma separar entrevista.mp3 --sacar personas --con-silencios      (una pista por persona, cada voz en su momento)
voxforma cortar ultimo --pista 1 --trozos 1:05-1:12 2:30-2:33,5      (sin --trozos recupera el audio entero)
voxforma entrenar a.wav b.wav -n "Mi voz" -c normal
voxforma cortar --voz-del-audio 1 --trozos 0:10-0:12      (quita trozos de una voz del audio preparado, antes de entrenar)
voxforma copiar ultimo -o C:\Musica --mp3
voxforma escribir AUDIO --desde 3 --hasta 15      (escribe lo que se dice; en «clonar», --dice auto hace lo mismo con la muestra)
voxforma mezcla ultimo 4 --pista 1      (volumen de una pista separada)
voxforma mezcla ultimo -3      (volumen de la voz en una canción convertida, de -12 a 12)
voxforma anadir-voz voz.zip      (una voz RVC descargada)
voxforma guardar-voz ultimo "Ana"
voxforma borrar ultimo --si
voxforma borrar-voz "Ana" --si
voxforma ajustes tema=lavanda negro=si
voxforma estado | voces | modelos | audios | ajustes | cancelar | terminar | soltar-gpu | recargar | abrir | cerrar
voxforma lote ordenes.txt
voxforma funciones      (las instaladas y lo que ocupa cada una)
voxforma quitar-funcion clonar --si
voxforma anadir-funcion clonar      (la descarga otra vez)
```

- Un AUDIO puede ser un archivo, `ultimo`, o el identificador que da `voxforma audios` (con `--pista N` si tiene varias).
- `entrenar` usa solo la voz que más habla. Con `--solo-preparar` dice qué voces encontró, y con `--voces 2` se elige otra. Con `--audio-de VOZ` entrena otra vez con el audio de una voz ya entrenada, sin limpiarlo de nuevo.
- Con `--musica` los coros se quedan como en la original; `--cambiar-coros` los cambia también.
- `terminar` acaba un entrenamiento antes de tiempo y se queda con lo mejor hasta ese momento; `cancelar` lo descarta.
- Cada resultado dice cuánto tardó (`tardo`, en segundos, con `--json`).
- Si está ocupado, espera su turno. Con Ctrl+C se cancela.
- `--json` da la respuesta para otros programas. El código de salida es 0 si salió bien y 1 si no.

## Buzón de pedidos (para un asistente de IA, o quien solo pueda dejar archivos)

Con Voxforma encendido (ventana abierta, o «Tener Voxforma siempre listo» en Ajustes):

1. Deja los audios de entrada, si hacen falta, en `C:\Voxforma\pedidos`. Las rutas de las órdenes se leen desde esa carpeta.
2. Crea `C:\Voxforma\pedidos\NOMBRE.txt` (UTF-8) con una orden por línea, sin la palabra `voxforma`. Desaparece en cuanto se recoge, en menos de 1 segundo.
3. Lee `C:\Voxforma\pedidos\respuestas\NOMBRE.json` hasta que diga `"terminado": true`. Cada orden trae `ok` y `audios[].archivo`, o `error`.

Se pueden dejar varios pedidos a la vez: esperan su turno y cada uno recibe lo suyo. Dentro de un pedido, `ultimo` es el último audio que hizo ese pedido. Mientras un pedido trabaja se puede dejar otro con `estado` o `cancelar`. Un pedido de hace más de una hora no se hace.
Si el .txt no desaparece, Voxforma está apagado.
