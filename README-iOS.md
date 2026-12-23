# Sound Check for iPhone and iPad (Xcode project)

A native SwiftUI app. It talks to the X Air mixer directly over Wi-Fi (no Mac needed to run it),
listens through the device microphone or a USB audio interface, and shows the spectrum,
EQ advice and feedback detection. It has a demo mode with no mixer.

Version 1.0, build 2 (this update adds the Checks and Sounds tabs).
Built by Darren Morgan. Copyright (c) 2026 Darren Morgan, PP Records UK. All rights reserved.

## What is in this version
- Channel buttons across the top (names exactly as set on the mixer), no dropdown
- The source (Lead vocal, Kick, Piano, Sax and so on, 31 in all) is guessed from the channel name; you can change it
- Every 1/3-octave number (20 Hz to 20k) along the bottom of the graph

New in build 2 (these were Mac-app only before):
- Checks tab
  - Auto gain: watches the channel for 8 seconds and suggests a preamp gain that puts the loudest peak at -12 dB.
    It never moves the gain more than 6 dB up in one go, and there is an Undo.
  - Compressor, gate and low cut: reads the channel from the mixer and says what stands out in plain words.
  - Noise floor: reads the quiet level of an input for 5 seconds with nothing playing, and looks for mains hum
    (50 or 60 Hz) if the app is also listening.
  - Room check with pink noise: plays quiet pink noise, listens for 30 seconds and shows the room in 1/3-octave
    bars with the sharp peaks and dips marked. "Test speakers (1 beep)" and "Play pink noise" are there too.
- Sounds tab: save what the mixer is set to now (EQ, low cut, compressor, gate, names, faders, mutes, preamp gains),
  look at it in plain words, put it back on the mixer (one channel or everything) and compare two saved sounds.

Safety, as in the Mac app
- The app only reads from the mixer unless you switch on Allow changes (More tab). Setting a gain, applying a saved
  sound and making a room-check cut all need it.
- Pink noise and the beep are never louder than -15 dB, fade in over 3 seconds, stop by themselves after 10 minutes
  and stop at once if the app is not on the screen or the mixer is disconnected.
- Saved sounds stay on this iPhone or iPad. Nothing is sent anywhere. They are not shared with the saved sounds of the
  Mac app, and a sound can only be put back on the same mixer model it was saved from.
- This Xcode app has no licence code screen (the Mac app has one).

IMPORTANT: this project could not be compiled where it was written (no Xcode or Swift there). The code was
syntax-checked only, and the sums were checked against the Mac app's own answers using a copy written in Python.
So expect that Xcode may show a red error on the first build. Use the GitHub check below: it builds the app and also
runs a self-test, and it tells you in plain words which one failed. Send me the lines it shows and I will fix them.

## What you need
- A Mac with Xcode (free, Mac App Store). Xcode 15 or newer.
- An iPhone or iPad on iOS 16 or newer, and a USB cable (or the Simulator, which needs no cable).
- A free Apple ID. No paid developer account is needed to run it on your own device.
- The mixer and the iPhone/iPad on the same Wi-Fi.

## Steps (Mac with Xcode)

1. Unzip SoundCheck-iOS.zip. You get a folder called SoundCheck.
2. Install XcodeGen (it turns project.yml into the Xcode project). Open Terminal and run:
       brew install xcodegen
   No Homebrew? Install it first from https://brew.sh (one line to paste), then run the line above.
3. In Terminal:
       cd path/to/SoundCheck
       xcodegen generate
   (Tip: type "cd " then drag the SoundCheck folder into the Terminal window.)
   This creates SoundCheck.xcodeproj.
4. Double-click SoundCheck.xcodeproj. Xcode opens.
5. Click the blue SoundCheck project at the top of the left list, then the SoundCheck target, then
   "Signing & Capabilities". Tick "Automatically manage signing". Under Team choose "Add an Account..."
   and sign in with your Apple ID, then pick your name as the Team.
   If it says the bundle identifier is taken, change it to something unique, for example
   com.yourname.soundcheck.
6. Try it in the Simulator first: at the top choose "iPhone 15" (any iPhone) and press the Play button.
   Open the app and tap "Try the demo" on the first screen. The Simulator has no real microphone.
   In the demo the Checks tab gives made-up answers (no sound is played).
7. Run it on your own iPhone/iPad:
   - Plug it in, unlock it, tap Trust if asked.
   - iPhone only: Settings > Privacy & Security > Developer Mode > On, then it restarts.
   - In Xcode, pick your phone at the top (instead of the Simulator) and press Play.
   - First launch: Settings > General > VPN & Device Management > your Apple ID > Trust.
8. When the app asks, tap Allow for the Microphone and for Local Network. Without Local Network
   the app cannot find the mixer.
9. Connect screen: type the mixer IP (shown on the mixer app or your router), choose the model, tap Connect.

Free Apple ID apps expire after 7 days. Press Play in Xcode again to renew. A paid Apple Developer account
($99/year) lets you use TestFlight with no expiry.

## No Mac? Check that it compiles on GitHub
Put the ios folder in your GitHub repo, and the file ios-build.yml in .github/workflows (made by hand in GitHub,
see HOW-TO-UPDATE-IOS-APP.txt). Then Actions > "Check iOS app builds" > Run workflow. It runs two jobs:
- selftest: runs the new checks on fixed inputs and compares them with the Mac app's answers.
  It ends with "SELF-TEST: ALL PASSED" when they agree.
- build: builds the whole app for the iOS Simulator. "BUILD SUCCEEDED" means it compiles.
Open a finished run and look at the top of the page: the result is written there in plain words, with the lines to
send me if something failed. A green tick on both means the app compiles and the sums agree. This only checks it
builds; you still need a Mac with Xcode to put it on a phone. For an iPhone without a Mac, use the Mac app with the
phone option (iPhone/iPad opens the page in Safari on the same Wi-Fi) or the demo website.

To run the self-test yourself on a Mac with Xcode or the command line tools:
       cd path/to/ios
       sh SelfTest/run.sh

## If something goes wrong
- "xcodegen: command not found": run step 2 again, then close and reopen Terminal.
- Red errors on first build: copy the first error line and send it to me.
- Mixer not answering: same Wi-Fi? Correct IP? Local Network allowed (Settings > Sound Check)? Guest Wi-Fi often blocks it.
- No sound in the graph: tap Start listening; check the Microphone permission.
- No pink noise heard: raise the Level slider a little (it stops at -15 dB on purpose), raise the volume, or check
  the cable. The screen says where the sound is going ("Playing through ...").
- The app never changes the mixer unless you switch on Allow changes.
