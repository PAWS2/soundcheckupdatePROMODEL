THE FIVE BUILD FILES: PASTE EACH INTO GITHUB BY HAND
====================================================
GitHub's "Upload files" skips folders whose name starts with a dot, so these five files cannot be dragged in.
For EACH file below: in your repo press Add file > Create new file. In the name box type the path from the right
column (typing each / makes a folder). Open the file from this folder in a text editor, select all, copy,
paste into the big box, then press Commit changes.

  This file                  Type this as the name in GitHub
  --------------------       -------------------------------------
  pages.yml                  .github/workflows/pages.yml
  build-mac.yml              .github/workflows/build-mac.yml
  build-windows.yml          .github/workflows/build-windows.yml
  build-linux.yml            .github/workflows/build-linux.yml
  ios-build.yml              .github/workflows/ios-build.yml      (optional)

Do this AFTER the program files are uploaded and AFTER you switched on Pages (Settings > Pages > Source: GitHub Actions).
build-mac.yml starts a Mac build by itself as soon as you save it. That is normal.

WHAT EACH ONE DOES
  pages.yml          builds the browser demo and the phone web app and publishes them on GitHub Pages
  build-mac.yml      builds the Mac app for Apple Silicon and for Intel (two .dmg files)
  build-windows.yml  builds SoundCheck.exe
  build-linux.yml    builds SoundCheck-Linux.tar.gz
  ios-build.yml      only checks that the Xcode source in the ios folder compiles

The Mac, Windows and Linux builds start the new app and check its page before they make the download. If a check
fails, the build goes red and says what is old or missing. If a build goes red, open the run, click the red step, and send me the last 20 lines.
