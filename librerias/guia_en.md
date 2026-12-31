# Voxforma from the terminal

What Voxforma is and how it is built: see `README.md`.
Everything the window does can be done with `C:\Voxforma\voxforma COMMAND` (if you installed it in another folder, use yours instead of `C:\Voxforma` here and below). If Voxforma is closed, it starts by itself, without a window.
Help: `voxforma -h` and `voxforma COMMAND -h`. Audio is saved in `C:\Voxforma\salidas`.

```
voxforma create "Hello everyone" -d "young woman, cheerful" --save "Anna"
voxforma clone "Good morning" -r sample.mp3 --from 2 --to 12 --transcript "what is said there"
voxforma clone "Good morning" -g "Anna"
voxforma convert song.mp3 -v "Voice name" --music -o C:\Music\version.mp3
voxforma convert last -v "Voice name" --octave high      (or --formants female|male --strength 40)
voxforma separate song.mp3 --extract stems      (or people, backing, vocals, echo, noise)
voxforma separate interview.mp3 --extract people --keep-silences      (one track per person, each voice at its original time)
voxforma cut last --track 1 --parts 1:05-1:12 2:30-2:33.5      (without --parts the whole audio comes back)
voxforma train a.wav b.wav -n "My voice" -c normal
voxforma cut --audio-voice 1 --parts 0:10-0:12      (removes parts from a voice in the prepared audio, before training)
voxforma copy last -o C:\Music --mp3
voxforma transcribe AUDIO --from 3 --to 15      (writes what is said; in “clone”, the auto value of the sample text does the same)
voxforma mix last 4 --track 1      (volume of a separated track)
voxforma mix last -3      (vocal volume in a converted song, from -12 to 12)
voxforma add-voice voice.zip      (a downloaded RVC voice)
voxforma save-voice last "Anna"
voxforma delete last --yes
voxforma delete-voice "Anna" --yes
voxforma settings theme=lavender black=yes
voxforma status | voices | models | audios | settings | cancel | finish | free-gpu | reload | open | close
voxforma batch commands.txt
voxforma features      (the installed ones and how much space each takes)
voxforma remove-feature clone --yes
voxforma add-feature clone      (downloads it again)
```

- An AUDIO can be a file, `last`, or the identifier given by `voxforma audios` (with `--track N` if it has several).
- `train` uses only the voice that speaks the most. `--prepare-only` tells which voices it found, and `--voices 2` picks another one. `--audio-from VOICE` trains again with the audio of a voice you already trained, without cleaning it again.
- With `--music` the backing vocals stay as in the original; `--change-backing` changes them too.
- `finish` ends a training early and keeps the best result so far; `cancel` discards it.
- Each result says how long it took (`tardo`, in seconds, with `--json`).
- If it is busy, it waits its turn. Ctrl+C cancels.
- `--json` gives the answer for other programs; its field names are always in Spanish. The exit code is 0 if it went well and 1 if not.

## Request box (for an AI assistant, or anyone who can only leave files)

With Voxforma running (window open, or “Keep Voxforma always ready” in Settings):

1. Leave the input audio, if needed, in `C:\Voxforma\pedidos`. Paths in the commands are read from that folder.
2. Create `C:\Voxforma\pedidos\NAME.txt` (UTF-8) with one command per line, without the word `voxforma`. It disappears as soon as it is picked up, in less than 1 second.
3. Read `C:\Voxforma\pedidos\respuestas\NAME.json` until it says `"terminado": true`. Each command brings `ok` and `audios[].archivo`, or `error`.

You can leave several requests at once: they wait their turn and each one gets its own result. Within a request, `last` is the last audio that request made. While a request is running you can leave another one with `status` or `cancel`. Requests older than one hour are not run.
If the .txt does not disappear, Voxforma is not running.
