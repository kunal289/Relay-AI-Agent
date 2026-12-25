# Relay · voice-controlled computer use

A local agent that reads screen pixels while it listens. Say **“click network, no, click printer”** and only Printer should open. Move the target after the agent decides where to click and it must find it again.

[Watch the 42-second demo](demo/Relay-Demo.mp4) · [Architecture](ARCHITECTURE.md) · [Measurements and raw data](BENCHMARKS.md)

![Relay correcting a spoken instruction in the support desk](demo/correction.jpg)

The computer-use task is selecting a visible word with a left click. The included IT support lab has six queues and a working ticket view. An optional Windows adapter can target visible words in another foreground application. Offline speech recognition uses PocketSphinx. Tesseract locates text from pixels. Planning is deterministic and vocabulary-constrained. No API key is needed.

**Measured in a virtual Qt window using two synthetic voices** — 40/40 correct concurrent clicks and four successful cancellations. Median end-of-speech to click was 288 ms versus 414 ms sequentially. The median from speech onset was 1.15 s. Microphone and Windows results remain unverified.

## Windows quick start

1. Install 64-bit Python 3.12 with the Python launcher and [Tesseract 5](https://tesseract-ocr.github.io/tessdoc/Installation.html) with English language data. Choose the standard Tesseract-OCR folder under Program Files or put tesseract.exe on PATH.
2. Extract the ZIP first. Double-click **Start-Relay.bat** in the project folder. It creates a virtual environment, installs the pinned packages and runs the synthetic replay. The app closes after the last result. The bundled MP4 also plays without Python.
3. For microphone mode, allow microphone access for desktop applications. Open PowerShell in the folder and use the last command below. Run the whole block for manual setup.

```powershell
py -3.12 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe -m relay.run demo
.\.venv\Scripts\python.exe -m relay.run mic
```

The remaining examples use `python` from the virtual environment. On Windows you can substitute `.\.venv\Scripts\python.exe` directly.

## Linux quick start

Install Python 3.12 with venv, Tesseract 5 with English data and PortAudio for live speech. On Debian-like systems the relevant runtime packages include tesseract-ocr, tesseract-ocr-eng, libportaudio2 and libxcb-cursor0. For the optional recorder install FFmpeg with libx264. Use a graphical session for interactive modes.

```sh
python3.12 -m venv .venv
. .venv/bin/activate
python -m pip install -r requirements.txt
python -m relay.run demo
python -m relay.run mic
```

The replay feeds WAV blocks directly to the recognizer. On Windows it also tries speaker playback. For audible playback on other platforms use the video. Headless runs require no microphone or speakers.

## Try the agent

| Say or do | Expected result |
| --- | --- |
| Click camera | Camera opens and displays a ticket |
| Select storage | Storage opens |
| Click network no click printer | Only Printer opens if spoken as one phrase |
| Cancel | No click on this utterance |
| Press Space | Reorder the queues to test visual grounding |
| Press Escape | Close the lab |

The six labels are network, printer, storage, camera, audio and display. Use click, select or choose. Speak continuously for corrections and leave a short pause between commands. In live lab mode, 440 ms of quiet ends an utterance by default. Use `--pause-ms 600` to wait longer. The synthetic benchmark and the separate desktop adapter keep the original 260 ms setting. Try `--threshold 250` for a noisy room or lower the default of 160 for a quiet microphone. The default input must support 16 kHz mono. This is a closed vocabulary recognizer and can mishear unrelated speech. The Qt lab confines all clicks to the test grid.

### Avoiding extra clicks and split speech

The demo and benchmark lock out manual button selection and the Space shortcut. The live lab still accepts both. If a short phrase is split, try the optional push-to-talk mode.

```powershell
.\.venv\Scripts\python.exe -m relay.run mic --hold
```

Focus the Relay window. Hold F8 before saying “click camera”, then release just after the last word. A release ends one instruction. Losing focus during a held phrase discards it. Release within eight seconds. Quiet audio below the threshold will not start a command. Use a short, clear phrase. If PocketSphinx reports a grammar mismatch or Relay shows rejected, no complete command was recognized. Retry. No automatic retry clicks are sent. F8 only changes segmentation and cannot guarantee correct recognition.

The bundled video and CSVs document the original synthetic runs. The additional summary in results/replay-check.csv records a new check with manual input locked. Live hardware results are still unverified.

## Windows desktop adapter

**Use a disposable practice window only.** Preview is the default. Open [the practice page](examples/practice.html) locally in a browser on the primary display. At 100% display scaling and browser zoom, full screen with F11, the grid starts at the top left. Run the following in a terminal and switch to the full-screen page within five seconds. Adjust the box to physical pixels if necessary. Keep the full box inside the foreground window.

```powershell
python -m relay.desktop --box 0 0 720 226 --labels network printer storage camera audio display
```

Say “click printer”. Press Escape and check the point printed in the terminal. Repeat the command with `--execute` only after checking the preview. Hold F8 from before speaking until the action finishes. The button changes the page's click count. Press Space to rearrange buttons. Escape or a window switch stops the loop. A hover change can suppress a click. The adapter works with other single-word English labels in the decoder dictionary. Never use it on sensitive, destructive or payment controls. It cannot evaluate what a button does.

## Verify and reproduce

```sh
python -m unittest discover -s tests -v
python -m relay.report
python -m relay.stress
python benchmark.py
python -m relay.run demo --headless --record replay.mp4 --output replay.csv
```

The tests cover actual speech decoding, six labels across seven grid states, duplicates, confidence, cancellation, expiry, stale pixels and cache reuse. The benchmark replaces the CSVs in results. The recorder uses FFmpeg and only captures the synthetic lab. The checked-in audio is enough to run everything. To regenerate speech, use FFmpeg with the Flite filter and run `python make_audio.py`.

## Limits and attribution

The action set is restricted to labelled clicks. There is no general-purpose visual reasoning or arbitrary dictation. Narrow scope makes it possible to test screen movement, revisions and backpressure directly. OCR depends on fonts, contrast and language data. Installation needs internet access for packages. Inference itself is local. Synthetic fixtures were generated with Flite voices slt and rms. Development and testing used AI coding assistance. The [Scogo engineering challenge](https://lnkd.in/p/gXBEYu4v) inspired this project.
