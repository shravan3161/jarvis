# The setup program for Windows

`build.py` makes one file, `Jarvis-Setup-{version}.exe`, that sets Jarvis up on another PC with Windows 11, or Windows 10 from version 2004 on (nobody has tried it on a real Windows 10 yet). It is written in C# (`source`) and made with the compiler that every Windows has, so nothing has to be installed to build it.

The file holds only Jarvis' own program. Python, the packages and the models are loaded on the other PC from their makers (python.org, PyPI, GitHub, Hugging Face), each checked against the SHA-256 in `pieces.json`. It sets up for the current user, without an administrator, in `%LOCALAPPDATA%\Programs\Jarvis`, with an icon in the start menu, one on the desktop if wished, and a line in Windows' list of installed apps, from where it is removed again.

## Building it

In the folder of Jarvis, with its own Python:

```
.venv\Scripts\python.exe -X utf8 installer\pieces.py .
.venv\Scripts\python.exe -X utf8 installer\build.py . installer\out
```

- The first line is only needed after `requirements.txt` has changed. It asks python.org and PyPI for addresses and sizes, and loads no package. If it was forgotten, the second one says so and stops.
- The second line puts in everything that is in the folder `jarvis`, and then looks into the finished file (`check.py`). A key, an address, a folder or a name of whoever builds it, `data`, `.env`, a log, or a kind of file that it doesn't know: then it removes the file again and says why.
- Beside the file lies the text to send along. It explains the blue warning of Windows, which comes because the file has no paid signature.

A higher number in `jarvis\__init__.py` makes the file an update: it loads only what has changed, and keeps `data`, `skills` and `.env`.

## The website for all devices

```
.venv\Scripts\python.exe -X utf8 installer\site.py . installer\out installer\out\site
```

It puts together `site` (the page that recognises the device), `app` (Jarvis for the browser) and the finished setup file, and looks for anything private in them. The folder can be put on any web space as it is: `app\READ ME.md` says how. After every change in `app` or `jarvis`, build both again.

## Trying it

`tests\test_setup.py` runs the checks in `try\trial.py` with a small toy in place of Jarvis. They use `--trial {folder}`: then the desktop, the start menu, the registry and the program's folder are all inside that folder, a server on this PC plays the makers, and the windows are on a desktop that nobody sees.

With the real Jarvis, put together again from what is installed here (takes about 1.5 GB for the time of the trial):

```
set JARVIS_SETUP_TRIAL=C:\some\short\folder
.venv\Scripts\python.exe -X utf8 installer\pieces.py . %JARVIS_SETUP_TRIAL%\pieces.json %JARVIS_SETUP_TRIAL%\names.txt
.venv\Scripts\python.exe -X utf8 installer\try\world.py real
.venv\Scripts\python.exe -X utf8 installer\build.py . %JARVIS_SETUP_TRIAL%\sources\real-out %JARVIS_SETUP_TRIAL%\sources\real.json
.venv\Scripts\python.exe -X utf8 installer\try\trial.py R3
```
