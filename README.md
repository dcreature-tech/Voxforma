# Voxforma

**English** | [Español](README.es.md)

Create, copy, change, separate and train voices on your own Windows PC. One window, no accounts or subscriptions, and no internet once installed: your audio never leaves your computer.

![Voxforma](docs/captura.png)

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

## What you need

| | |
|---|---|
| **System** | 64-bit Windows 10 or 11 |
| **Graphics card** | NVIDIA GTX 16, RTX 20 or newer, ideally with 8 GB of memory or more, with an up-to-date driver. With a GTX 10 or older, or without an NVIDIA card, it also works, but it uses the processor and is much slower: on a PC with a GTX 1060, a 4-second clip took just over a minute and training on 4 minutes of audio took about 4 hours |
| **Free space** | About 20 GB during installation with everything. You can choose which features to install: without Create and Clone, about 12 GB is enough |
| **Internet** | Only to install: it downloads about 14 GB |
| **Browser** | Edge (included with Windows) or Chrome, to show the window |

You do not need to install Python, Applio, Qwen3-TTS or Ultimate Vocal Remover.

## Install

1. [Download the `.zip`](https://github.com/dcreature-tech/Voxforma/archive/refs/heads/main.zip) (or green **Code** button, then **Download ZIP**) and extract all of it: right click, **Extract all**.
2. Open **Instalar - Install.bat**. If Windows warns that it does not recognize the app, click **More info** and **Run anyway**.
3. Choose the folder, tick the features you want and press **Install**. With everything, it downloads about 14 GB. If it is interrupted, open it again and it continues where it left off.

A shortcut is left on your desktop. To update, do the same over the same folder: it only downloads what is missing and leaves your voices and audio alone. To remove it, delete the folder.

The app opens in the language of your system if it is one of its nine, and in English otherwise. The installer, the terminal and these guides are in English and Spanish.

## First steps

- **Create a voice:** describe the voice, write the text and generate. If you like it, save it to use it in Clone.
- **Clone a voice:** add a clean 5 to 15 second recording, write what is said in it, and the new text.
- **Change the voice in a song:** in Convert, add an RVC voice (a `.zip`, or the `.pth` with its `.index`), drop the song and tick that it has music. Voxforma does not include any RVC voices: use your own or build one in Train.
- **Separate:** drop the audio or video and choose what you want to get.
- **Train a voice:** drop recordings of one person, ideally 10 minutes or more. Voxforma cleans them, lets you listen and cut what does not belong, and then trains. The epochs are added to the name, for example `Ana_200e`. The cleaned audio is saved next to the voice, so you can reuse it later to train at another level. If you share a voice's folder, remove `audio de entrenamiento.flac` first.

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
- **Freeing up space:** in Settings, “Installed features”, remove the ones you do not use. Their models are deleted and their tab disappears; your voices and audio stay. **Add** brings them back at any time.
- **“Is an older card”:** your card is older than the GTX 16 and RTX 20 series, and PyTorch no longer supports it. Voxforma works, but it uses the processor instead and is much slower.
- **An RVC voice asks to download a file:** a few voices were trained with a different model (378 MB). It is downloaded only the first time you use one of them.
- **The download is interrupted:** open **Instalar - Install.bat** again. It continues where it left off.
- **“No NVIDIA graphics card was found”:** install the driver from nvidia.com and try again.
- **The card runs out of memory:** close games and other programs that use it.
- **The voice in a song is hard to understand:** lower the similarity to the chosen voice, or separate the backing vocals.
- **Anything else:** [open an issue](https://github.com/dcreature-tech/Voxforma/issues) saying what you were doing, and attach the file from the `registro` folder (`instalacion.txt` if it happened while installing). Check it first: it may contain names of your folders and audio.

Without Clone installed, Create only accepts texts of up to 600 characters.

## Limits

It does not change voices live, it cannot separate two people speaking at the same time, and spoken texts come in Spanish, English, Portuguese, French, Italian, German, Japanese, Korean, Chinese and Russian. It is designed for 8 GB NVIDIA cards.

## Responsible use

Only use voices of people who have given you permission, and say when an audio was made with AI. Do not use it to deceive or to impersonate anyone.

## Credits

Voxforma builds on the work of others: Qwen3-TTS, Applio and RVC, Ultimate Vocal Remover, Demucs, WeSpeaker and more. The full list and their licenses are in [TERCEROS.md](TERCEROS.md).

## License

Voxforma is by Dcreature and is released under the MIT license ([LICENSE](LICENSE)): you can use, change and share it if you keep that notice. Parts by other authors keep their own ([TERCEROS.md](TERCEROS.md)).

Want to modify it? [librerias/leeme_en.md](librerias/leeme_en.md) explains each file (the code and its comments are in Spanish). If you find it useful, you can [support the project](https://www.paypal.com/ncp/payment/D6A9HJA2HRBJ2).
