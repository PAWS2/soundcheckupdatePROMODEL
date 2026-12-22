SOUND CHECK TEST-CLIP TOOLS
===========================
Two small programs that test Sound Check's listening on recordings. They are for whoever is doing the testing.
You do NOT need to run them to help: just record clips (see HOW-TO-RECORD-TEST-CLIPS.txt) and send them.

THE FILES
  HOW-TO-RECORD-TEST-CLIPS.txt   plain-language guide to recording and sending clips (give this to testers)
  clip-labels-template.csv       an empty labels sheet, if you want to say what was happening in clips that have no note
  clip_test.py                   plays clips through the real listening engine and writes a report
  make_test_clips.py             makes the computer-made baseline clips (27 clips with labels)
  baseline-results.md / .csv     what the engine did on those computer-made clips (read the warning at the top first)

WHAT YOU NEED
Python 3 with numpy installed (pip3 install numpy). If a clip is not a .wav file you also need ffmpeg, or just send .wav.
The tools use soundcheck.py and stagehand_mixer.py from the repo (two folders up). To use another copy:  --app FOLDER
They use a throw-away home folder, so your own Sound Check settings and saved sounds are never touched.

1) TEST REAL CLIPS
   Put the .wav files in one folder, for example my-clips. Keep the .txt note that Sound Check saved next to each .wav.
   (Sound Check R20 only keeps and saves a clip when the person ticks "Keep the last 30 seconds" and then chooses "Save it".)
   Run:   python3 tools/test-clips/clip_test.py my-clips
   Read:  clip_report.md   (and clip_results.csv)
   A clip saved with "Sound Check was right" or "False alarm" labels itself. For other clips, add a labels.csv in the
   same folder (copy clip-labels-template.csv) saying what was really happening. Without a label, the clip is
   still played and listed, but not scored.
   Options:  --labels FILE   --report FILE   --csv FILE   --max-secs N   --only TEXT   --app FOLDER

2) MAKE AND TEST THE COMPUTER-MADE BASELINE
   python3 tools/test-clips/make_test_clips.py baseline-clips
   python3 tools/test-clips/clip_test.py baseline-clips
   (The 27 clips use fixed random seeds, so you get the same clips every time. A run takes about a minute.)

HOW TO READ THE REPORT
  right         it flagged what was really happening, and nothing else
  false alarm   it flagged something that was not happening
  missed        a real problem it did not flag
  soft flag     "Possible feedback" asks the person to decide, so it is listed but not counted as a false alarm
  first flag    how many seconds into the clip the warning appeared
Remember: a handful of clips cannot measure accuracy. Look for patterns across many clips before changing anything.
