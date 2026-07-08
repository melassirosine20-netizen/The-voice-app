[app]

title = AI Voice-Over Generator
package.name = voicegenerator
package.domain = org.brya.voicegen

source.dir = .
source.include_exts = py,kv,png,jpg,jpeg,atlas
version = 1.0

# Pure-Python / pip requirements needed at build time.
# aiohttp is only used by edge-tts's optional voice-list helper; the
# actual TTS streaming connection goes over the `websockets` library,
# and its subtitle helper imports `srt` -- both are required or the
# app crashes on launch (edge_tts is imported at module load time).
# multidict / yarl / frozenlist are aiohttp's C-extension dependencies
# and are the most likely single point of build failure in this list --
# if a build fails on one of these, that's the first place to check.
requirements = python3,kivy==2.3.0,requests,certifi,charset-normalizer,idna,urllib3,aiohttp,attrs,multidict,yarl,frozenlist,async-timeout,websockets,srt,edge-tts,plyer,pyjnius

orientation = portrait
fullscreen = 0

# Uncomment and point this at a 512x512 PNG once you add your own icon
# to the data/ folder. Left commented out so the build works immediately
# with Buildozer's default icon.
# icon.filename = %(source.dir)s/data/icon.png

android.permissions = INTERNET

# Reasonably recent API levels; adjust if your Buildozer/p4a version
# pins different defaults.
android.api = 33
android.minapi = 23
android.ndk_api = 23
android.archs = arm64-v8a, armeabi-v7a

# Required when targeting API 29+: Gradle needs AndroidX, and recent
# support libraries (including what plyer pulls in) assume it.
android.enable_androidx = True

android.allow_backup = True
android.accept_sdk_license = True

# Left unset deliberately: the buildozer-action workflow pins
# `buildozer_version: stable`, which brings its own known-good p4a
# version. Forcing `p4a.branch = master` here would override that with
# the bleeding-edge (and possibly broken) p4a branch, working against
# the stability the workflow is pinning for. If you need a specific
# p4a version, pin an explicit tag/commit here instead of a branch.
# p4a.branch =

[buildozer]
log_level = 2
warn_on_root = 1
