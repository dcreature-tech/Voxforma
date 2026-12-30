# Voxforma

**English** | [Español](README.es.md)

Create, copy, change, separate and train voices on your own Windows PC. One window, no accounts or subscriptions, and no internet once installed: your audio never leaves your computer.

![Voxforma](docs/captura.png)

## What it does

| Tab | What it is for |
|---|---|
| **Create** | Creates a voice from a description (“young woman, deep voice”) and makes it say a text. The voice can be saved to use it in Clone. |
| **Clone** | Copies the voice in a 5 to 15 second recording and makes it say a text. No training needed. |
| **Convert** | Changes the voice in a recording to one of the RVC voices. If it is a song, it takes the vocals out, changes them and mixes them back with the music; the backing vocals can stay as in the original. Formants make the voice more feminine or masculine without changing the notes. |
| **Separate** | Splits audio into vocals and music; into lead vocals, backing vocals and music; or into vocals, drums, bass and other. It also gives one track per person who speaks (continuous, or with silences so it lines up with the original), and removes echo or noise. Parts of any track can be cut out and brought back later. |
| **Train** | Builds a new RVC voice from someone's recordings. It cleans them first by itself: removes music, echo and noise if there are any, trims silences and sets aside other people speaking. You can play each voice it found, choose, and cut out by hand whatever does not belong. |

In Create and Clone, the result can also be passed through an RVC voice. All audio appears in “Your audio”, with WAV or MP3 download, a timeline to jump anywhere, and how long each one took to make.
Settings has the language (Spanish or English), 20 themes, a pure black background, text size, how it opens, the sound notice, when to release the graphics card, keeping Voxforma always ready in the background, and the donation button.

## What you need

| | |
|---|---|
| **System** | 64-bit Windows 10 or 11 |
| **Graphics card** | NVIDIA, ideally with 8 GB of memory or more, with an up-to-date driver. It will not work well without one |
| **Free space** | About 21 GB during installation. Clone and Create are chosen separately: about 4 GB less without one of them, about 8 GB less without both |
| **Internet** | Only to install: it downloads about 14 GB |
| **Browser** | Edge (included with Windows) or Chrome, to show the window |

You do not need to install Python, Applio, Qwen3-TTS or Ultimate Vocal Remover.

## Install

1. [Download the `.zip`](https://github.com/dcreature-tech/Voxforma/archive/refs/heads/main.zip) (or green **Code** button, then **Download ZIP**) and extract all of it: right click, **Extract all**.
2. Open **Instalar - Install.bat**. If Windows warns that it does not recognize the app, click **More info** and **Run anyway**.
3. Choose the folder, tick Clone, Create or both, and press **Install**. With everything, it downloads about 14 GB. If it is interrupted, open it again and it continues where it left off.

A shortcut is left on your desktop. To update, do the same over the same folder: it only downloads what is missing and leaves your voices and audio alone. To remove it, delete the folder.

The installer and the app open in English or Spanish, depending on your system.

## First steps

- **Create a voice:** describe the voice, write the text and generate. If you like it, save it to use it in Clone.
- **Clone a voice:** add a clean 5 to 15 second recording, write what is said in it, and the new text.
- **Change the voice in a song:** in Convert, add an RVC voice (a `.zip`, or the `.pth` with its `.index`), drop the song and tick that it has music. Voxforma does not include any RVC voices: use your own or build one in Train.
- **Separate:** drop the audio or video and choose what you want to get.
- **Train a voice:** drop recordings of one person, ideally 10 minutes or more. Voxforma cleans them, lets you listen and cut what does not belong, and then trains.

The first audio of each session takes longer, because the model has to be loaded onto the card. On a laptop RTX 5060, cloning a short text takes about a minute and a half, and changing the voice in a song about a minute.

## How it works

```
                    window (web/)     terminal (voxforma.py)     pedidos/
                           \                    |                    /
                            servidor.py (only on 127.0.0.1:7870)
                           /          |             |            \
                  motor_qwen     motor_rvc     motor_uvr     motor_entrenar
                create, clone     convert      separate      prepare, train
```

For a song, the path is: take the vocals out of the music, take out the backing vocals, change the lead voice, adjust the formants if you asked for it, and mix everything back at the original volume.

The server does one job at a time and keeps only one model on the card, so that it fits in 8 GB. It only accepts connections from your own PC.

## From the terminal

Everything the window does can also be done with commands:

```
voxforma clone "Good morning" -r sample.mp3
voxforma convert song.mp3 -v "Voice name" --music
voxforma separate song.mp3 --extract stems
```

Full guide: [librerias/guia_en.md](librerias/guia_en.md).

## If something fails

- **Windows does not let you open the installer:** it is not signed. Click **More info** and **Run anyway**.
- **Adding Clone or Create later:** close Voxforma, open **Instalar - Install.bat** in its folder and tick what is missing. Without Clone, Create only accepts texts of up to 600 characters.
- **Freeing up space:** if you do not use Create, close Voxforma and delete `modelos\voz\VoiceDesign`. If you do not use Clone, delete `modelos\voz\Base`.
- **The download is interrupted:** open **Instalar - Install.bat** again. It continues where it left off.
- **“No NVIDIA graphics card was found”:** install the driver from nvidia.com and try again.
- **The card runs out of memory:** close games and other programs that use it.
- **The voice in a song is hard to understand:** lower the similarity to the chosen voice, or separate the backing vocals.
- **Anything else:** [open an issue](https://github.com/dcreature-tech/Voxforma/issues) saying what you were doing, and attach the file from the `registro` folder (`instalacion.txt` if it happened while installing). Check it first: it may contain names of your folders and audio.

## Limits

It does not change voices live, it cannot separate two people speaking at the same time, and spoken texts come in Spanish, English, Portuguese, French, Italian, German, Japanese, Korean, Chinese and Russian. It is designed for 8 GB NVIDIA cards.

## Responsible use

Only use voices of people who have given you permission, and say when an audio was made with AI. Do not use it to deceive or to impersonate anyone.

## Credits

Voxforma builds on the work of others: Qwen3-TTS, Applio and RVC, Ultimate Vocal Remover, Demucs, WeSpeaker and more. The full list and their licenses are in [TERCEROS.md](TERCEROS.md).

## License

Voxforma is by Dcreature and is released under the MIT license ([LICENSE](LICENSE)): you can use, change and share it if you keep that notice. Parts by other authors keep their own ([TERCEROS.md](TERCEROS.md)).

Want to modify it? [librerias/leeme_en.md](librerias/leeme_en.md) explains each file (the code and its comments are in Spanish). If you find it useful, you can [support the project](https://www.paypal.com/ncp/payment/D6A9HJA2HRBJ2).
