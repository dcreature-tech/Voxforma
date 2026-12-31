# Voxforma

A Windows program that creates, copies, changes, separates and trains voices. Everything runs on your own PC, on its graphics card and without internet.
It brings together in one window what Qwen3-TTS, Applio (RVC) and Ultimate Vocal Remover did. None of the three needs to be installed.

## Install

You need 64-bit Windows 10 or 11, an **NVIDIA** GTX 16, RTX 20 or newer graphics card (8 GB or more is best), about 20 GB of free space (less if you do not install everything), and internet only to install. With an older card, or without NVIDIA, it also works, but it uses the processor and is much slower.

1. Download the Voxforma `.zip` (green **Code** button, then **Download ZIP**) and extract all of it.
2. Open **Instalar - Install.bat**. If Windows warns that it does not recognize the app, click **More info** and **Run anyway**.
3. Choose the folder, tick the features you want and press **Install**. With everything, it downloads about 14 GB. If it is interrupted, open it again and it continues where it left off.

A shortcut is left on your desktop. To update, do the same over the same folder: it only downloads what is missing and leaves your voices and audio alone. To remove it, delete the folder.

## What it does

| Tab | What it is for |
|---|---|
| **Create** | Creates a voice from a description (“young woman, deep voice”) and makes it say a text. The voice can be saved to use it in Clone. |
| **Clone** | Copies the voice in a 5 to 15 second recording and makes it say a text. No training needed. It can write down what the sample says by itself (downloads 1.6 GB the first time). |
| **Convert** | Changes the voice in a recording to one of the RVC voices. If it is a song, it takes the vocals out, changes them and mixes them back with the music; the backing vocals can stay as in the original. Formants make the voice more feminine or masculine without changing the notes. |
| **Separate** | Splits audio into vocals and music; into lead vocals, backing vocals and music; or into vocals, drums, bass and other. It also gives one track per person who speaks (continuous, or with silences so it lines up with the original), and removes echo or noise. Parts of any track can be cut out and brought back later. Each track has its own volume. |
| **Train** | Builds a new RVC voice from someone's recordings. It cleans them first by itself: removes music, echo and noise if there are any, trims silences and sets aside other people speaking. You can play each voice it found, choose, and cut out by hand whatever does not belong. |

In Create and Clone, the result can also be passed through an RVC voice. All audio appears in “Your audio”, with WAV or MP3 download, a timeline to jump anywhere, and how long each one took to make.
Settings has the language (Spanish, English, Portuguese, French, German, Italian, Indonesian, Russian or Hindi), 19 themes, a pure black background, text size, how it opens, the sound notice, which features are installed (remove them to free up space, add them back later), when to release the graphics card, keeping Voxforma always ready in the background, and the donation button.

**Limits:** it does not change voices live, it cannot separate two people speaking at the same time, and spoken texts come in Spanish, English, Portuguese, French, Italian, German, Japanese, Korean, Chinese and Russian. It is designed for 8 GB NVIDIA cards.

How to use it from the terminal, or by leaving requests in a folder: see `TERMINAL.md`.

## What is in each folder

Folder names are in Spanish in both languages.

- `voces RVC`: the voices for Convert, one folder per voice (`.pth` and its `.index`). The ones you train here also hold `audio de entrenamiento.flac`, the cleaned audio, so it can be reused. Remove it before sharing the folder.
- `voces`: the voices saved for Clone.
- `salidas`: the audio made. `salidas/datos` has the details of each one.
- `pedidos`: the request box. `registro`: messages from each engine, to look for faults. `temporales`: emptied at startup, except the last audio prepared for training.
- `modelos`: the AI models. `python`: its own Python. `ajustes.json`: what was chosen in Settings. `config.json`: the port and the donation link.

## How it is built (for anyone who will modify it)

The code and its comments are in Spanish.

- `servidor.py`: the server (FastAPI, only on `127.0.0.1:7870`). It takes the requests, does one job at a time and saves the results. The window is Edge or Chrome in app mode.
- `web/`: the window, in plain JavaScript. `ingles.js` and the `idiomas` folder translate the texts: the key is the Spanish text. A new text is written in Spanish with `T('...')` and added to each of them; anything missing in one shows in English.
- `voxforma.py`: the terminal. It talks to the server. Its English texts are in `motores/ingles_terminal.py`.
- `motores/`: each engine is a separate process that takes orders through its input, one JSON line per order (`comun.py`).
  - `motor_qwen.py`: create and clone (Qwen3-TTS 1.7B).
  - `motor_rvc.py`: change the voice (RVC, with Applio's code in `modelos/conversion`).
  - `formantes.py`: makes the voice more feminine or masculine after converting it, without touching the notes.
  - `motor_uvr.py`: separate (MDX-Net, VR, Demucs, and Mel-Band RoFormer for backing vocals). `onnx_torch.py` runs the MDX models on the graphics card.
  - `motor_entrenar.py`: prepare audio and train. `hablantes.py` tells people apart (WeSpeaker embeddings); Separate uses it too.
- `librerias/`: code by others that is needed, and the guides in both languages. `README.md` and `TERMINAL.md` are copied from there at startup: edit the ones in `librerias`.

Good to know before touching anything:

- With 8 GB only one engine fits on the card. `dejar_solo()` unloads the others before using one.
- If `servidor.py` changes while Voxforma is open, it restarts with the reload button or when a request reaches the box, as long as it is not working. Changes in `web/` show after reloading.
- On Windows, importing numpy or torch while another thread waits on the input blocks the process. That is why `comun.py` checks the input without waiting on it.
- `torch.backends.cudnn.benchmark = True` hung training on an RTX 5060: do not enable it.
- Windows does not allow replacing a file that someone is reading: use `reemplazar()`.
- Training does not use Applio's trainer: it sets aside fragments it never trains on, measures with them and saves the best point, not the last one.
- `motores/funciones.py` knows which features are installed (`funciones.json`) and which files each one uses. A new model goes in `piezas.json` with `para` and the features that need it.
- `motores/instalar.py` is the installer (a tkinter window). What it downloads is in `motores/piezas.json`, with the address, size and SHA-256 hash of each file.

## Responsible use

Only use voices of people who have given you permission, and say when an audio was made with AI. Do not use it to deceive or to impersonate anyone.

## Credits

Voxforma builds on the work of others: Qwen3-TTS, Applio and RVC, Ultimate Vocal Remover, Demucs, WeSpeaker and more. The full list and their licenses are in `TERCEROS.md`.

## License

Voxforma is by Dcreature and is released under the MIT license (`LICENSE`): you can use, change and share it if you keep that notice. Parts by other authors keep their own (`TERCEROS.md`).
