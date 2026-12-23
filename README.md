# Sound Check

Sound Check version 1.0 (build 1). Built by Darren Morgan.
Copyright (c) 2026 Darren Morgan, PP Records UK. All rights reserved.

A live-sound assistant for Behringer / Midas X Air mixers (XR12, XR16, XR18, X18, MR12, MR18) and, in beta, X32 and M32 mixers (see `docs/X32-BETA.txt`). It shows the spectrum, finds feedback, hum and other problems, suggests tone fixes, and can walk you through a soundcheck one channel at a time, then save a PDF report of it. It only reads from the mixer unless "Allow changes" is ticked.

Code revision: R22.

## Try it

- **Demo in a browser, no install:** open `SoundCheck-Demo.html`, or the demo website once it is published (see below).
- **iPad or iPhone as a second screen:** press Share in the computer app and scan the picture with the iPad's Camera. See `docs/IPAD-AND-IPHONE.txt`.
- **Phone or tablet on its own:** the phone web app (iPhone, iPad, Android) and the Android app are described in `docs/PHONE-APP.txt` and `docs/ANDROID-APP.txt`.
- **Demo with Python:** `pip3 install numpy sounddevice`, then `python3 demo.py`.
- **With a mixer or a microphone:** `python3 mac_app.py` opens a start page in your browser. Choose Demo, Microphone only, Find my mixer for me, or enter the mixer's IP address.

## Built apps

The **Actions** tab builds the apps. Open a finished run and download the file under **Artifacts**.

| Workflow | What it makes |
|---|---|
| Build Mac app | `SoundCheck-AppleSilicon.dmg` and `SoundCheck-Intel.dmg` |
| Build Windows app | `SoundCheck.exe` and a README |
| Build Linux app | `SoundCheck-Linux.tar.gz` |
| Build Android app | `SoundCheck-Android.apk` (the phone microphone check as an Android app) |
| Publish demo website and phone app | the browser demo and the phone web app, on GitHub Pages |
| Check iOS app builds | optional check that the Xcode source in `ios/` compiles |

## What is in this repo

| Path | What it is |
|---|---|
| `soundcheck.py` | The program: server, listening engine and web page |
| `stagehand_mixer.py` | Talking to the mixer, spectrum and level maths |
| `mac_app.py` | The starter with the start page (used on Mac, Windows and Linux) |
| `demo_sim.js`, `build_demo.py` | Build the browser demo (`SoundCheck-Demo.html`) |
| `phone_engine.js`, `build_phone.py` | Build the phone web app |
| `SoundCheck.icns`, `SoundCheck.ico`, `icon-*.png`, `icon/` | The blue SOUNDCHECK PRO icon set (Mac, Windows, phone, source files) |
| `android/` | The Android app (Gradle project). GitHub builds it with the Build Android app workflow |
| `ios/` | Optional native iPhone and iPad app source (Xcode, X Air only) |
| `tools/test-clips/` | Tools and a how-to for testing the listening on real recordings |
| `tools/pretend-x32/` | A pretend X32 for trying X32 mode without a real console |
| `validate.py`, `validate_js.js`, `VALIDATION.md` | Self-check of the level and loudness maths |
| `docs/` | Notes for the iPad and iPhone, the phone app, the Android app and the X32 and M32 beta |

The program files are a matching set. Always upload them together.

Not affiliated with, or endorsed by, Behringer, Midas or Music Tribe. Behringer, Midas, X Air, X32 and M32 are trademarks of their owners.
