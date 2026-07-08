# AI Voice-Over Generator - Android App

Kivy/Buildozer port of the original Termux `my_voice.py` script.

## Project structure

Place all of these at the **root of your GitHub repository** (not in
subfolders, except `.github/workflows/build.yml` which must stay in
that exact path):

```
your-repo/
├── main.py                        # App entry point (Kivy App class)
├── gemini_client.py                # Gemini API logic (ported from original script)
├── voice_engine.py                 # edge-tts generation + block splitting + mp3 merge
├── storage_utils.py                # Settings + history persistence
├── voicegen.kv                     # UI layout (auto-loaded by Kivy, must sit next to main.py)
├── buildozer.spec                  # Android packaging configuration
├── requirements.txt                # For desktop testing only
└── .github/
    └── workflows/
        └── build.yml               # GitHub Actions: builds the APK automatically
```

## What changed vs. the original Termux script

- **File loading removed.** The app uses a big in-app text box instead
  of reading `.txt`/`.docx` from the Download folder — simpler, and it
  avoids bundling `python-docx`, which has no benefit on a phone where
  you can just paste text.
- **ffmpeg merging replaced.** Buildozer cannot reliably package the
  ffmpeg CLI binary. `voice_engine.merge_mp3_files()` instead
  concatenates the MP3 blocks directly (stripping ID3 tags between
  files), which plays back correctly in virtually all players. If you
  want gapless, re-encoded merging later, you can add an ffmpeg p4a
  recipe and swap that one function for a subprocess call — nothing
  else needs to change.
- **Threading added.** Kivy's UI must stay on the main thread, so the
  whole Gemini + TTS + merge pipeline now runs in a background
  `threading.Thread`, reporting progress back via `Clock.schedule_once`.
- **Storage.** Files save to the app's private data directory
  (`App.user_data_dir/voiceovers/`), which needs no runtime permissions
  on any Android version. A "Share / Open" button on each history
  entry lets you send the file elsewhere (e.g. to Files, WhatsApp, a
  cloud drive) via `plyer.share`.
- **History screen** lists the last 50 generated files with voice,
  character count, and timestamp, backed by a small JSON file.

## Testing on desktop first (recommended)

```bash
pip install -r requirements.txt
python main.py
```

This lets you catch UI/logic bugs before waiting on a full Android
build.

## Building the APK

### Option A — GitHub Actions (recommended, no local Android SDK needed)

1. Create a new GitHub repository.
2. Upload every file above, preserving the folder structure exactly
   (`.github/workflows/build.yml` must be at that path for GitHub to
   pick it up as a workflow).
3. Push to the `main` branch (or use the "Run workflow" button under
   the **Actions** tab — the workflow also supports manual triggering).
4. Wait for the **Build Android APK** workflow to finish. First builds
   take 20–40 minutes because python-for-android compiles Python and
   all dependencies from source; later builds are faster due to
   caching inside the Buildozer action.
5. Open the finished workflow run → **Artifacts** → download
   `voicegen-debug-apk`. Unzip it to get the `.apk` file.
6. Transfer the APK to your Android phone and install it (you'll need
   to allow "install unknown apps" for whichever app you use to open
   it, since it isn't from the Play Store).

### Option B — Building locally (Linux only, more setup)

```bash
pip install buildozer cython
sudo apt install -y git zip unzip openjdk-17-jdk python3-pip autoconf \
    libtool pkg-config zlib1g-dev libncurses5-dev libncursesw5-dev \
    libtinfo5 cmake libffi-dev libssl-dev build-essential
buildozer android debug
```

The APK will appear under `bin/`.

## Notes on the Gemini API key

There is no key baked into the app. Enter your own key on the
**Settings** screen the first time you run the app — it's saved
locally in `settings.json` inside the app's private storage and is
never uploaded anywhere by this code.

## Known build risks worth knowing about

`edge-tts` depends on `aiohttp`, which in turn depends on several
smaller packages (`multidict`, `yarl`, `frozenlist`, `attrs`,
`async-timeout`). These are all listed in `buildozer.spec`, and
python-for-android has recipes or pure-Python wheels for all of them
as of recent p4a releases — but toolchains change, so if a build fails
on one of these packages specifically, that's the first place to look
(check the Buildozer log for which recipe failed, then search the
python-for-android recipes repo for that package's current status).
