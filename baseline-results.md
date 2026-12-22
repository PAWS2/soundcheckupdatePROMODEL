# Baseline: Sound Check's listening engine on computer-made clips (22 December 2026; run on R19, the listening engine is unchanged in R20)

## Read this first

- The 27 clips in this test were **made by a computer program** (`make_test_clips.py`): synthetic voices, tones and noise. They are **not real recordings**.
- So this test proves the test rig works end to end and shows the gross behaviour of the listening engine. It does **not** measure how accurate Sound Check is on real sound. Please do not quote the numbers below as accuracy.
- Nothing in Sound Check was changed because of these results. Tuning waits for real clips (see `HOW-TO-RECORD-TEST-CLIPS.txt`).

## What it showed

**Found, when the problem is the main thing in the clip**

- Feedback building up over speech or a band: 6 of 7 clips, between 6 and 12 seconds after the clip began. The seventh (a tone that built up in only 2 seconds) got only a "Possible feedback" prompt, which asks the person to decide.
- Mains hum alone (flagged after 2.8 s) and low rumble alone (2.5 s), when nothing else was playing.
- Hiss, clipping, crackle, a silent channel and a very quiet channel.

**Not found**

- Mains hum about 12 dB below the voice. In a side test, hum under speech was only flagged once it was about as loud as the voice.
- Low rumble under speech, and moderately harsh S sounds.

**False alarms**

- Many "Boom" and "Mud" warnings on the computer-made voices, including clean ones. The computer-made voices keep every harmonic perfectly steady, which real voices do not, so this may be an artefact of the test clips and not a fault in Sound Check. Real clean-voice clips will settle it, so they are the first thing to record.
- The two "alone" clips (pure hum, pure rumble) also got Boom, Mud or Sibilance warnings. A pure tone or pure noise is not a real mix, so those extra warnings mean little.
- "Possible feedback" on a held organ note is the designed behaviour: it asks the person to decide.

The full table follows, as the tool wrote it.

---

# Sound Check clip test (R19)

Run on 2026-12-22 18:06. 27 clip(s).

## Summary

- Clips where Sound Check was completely right: **11 of 27**
- False alarms (it flagged something that was not happening): **24** in 14 clip(s)
- Misses (a real problem it did not flag): **5** in 5 clip(s)
- Soft flags ("Possible feedback", which asks the person to decide): 8 clip(s)

### By problem

| Problem | Clips with it | Found | Missed | False alarms on other clips |
|---|---|---|---|---|
| feedback | 7 | 6 | 1 | 0 |
| hum | 3 | 1 | 2 | 0 |
| boom | 1 | 1 | 0 | 8 |
| mud | 1 | 1 | 0 | 9 |
| sibilance | 1 | 0 | 1 | 5 |
| rumble | 2 | 1 | 1 | 0 |
| hiss | 1 | 1 | 0 | 2 |
| clipping | 1 | 1 | 0 | 0 |
| crackle | 1 | 1 | 0 | 0 |
| silent | 1 | 1 | 0 | 0 |
| quiet | 1 | 1 | 0 | 0 |

Clean clips (nothing wrong): 7. Of these, Sound Check stayed quiet on 3.

Feedback was flagged after a median of 6.9 s (fastest 6.2 s, slowest 12.2 s) from the start of the clip.

Frequency of the flagged feedback or hum: within 1/6 octave of the label in 5 of 6 clip(s).

## Clip by clip

| Clip | Source | Really happening | Sound Check flagged | Result | First flag (s) | Notes |
|---|---|---|---|---|---|---|
| boomy-140Hz | vocal | boom | boom, mud | false alarm | boom 3.3, mud 3.3 | Speech with 12 dB too much at 140 Hz |
| clean-band-full-mix | full | nothing | nothing | right |  | Kick, snare, hats, bass, chords and a voice, on target |
| clean-flute-like-sustained | woodwind | nothing | sibilance | false alarm | sibilance 13.8 | Nearly pure sustained note with vibrato, like a flute. A soft flag is acceptable |
| clean-organ-held-note | organ | nothing | mud, sibilance (soft: possible_feedback) | false alarm | mud 3.3, sibilance 18.9 | A held organ chord tone with strong harmonics. A soft flag is acceptable |
| clean-speech-female | vocal | nothing | boom, mud | false alarm | boom 3.3, mud 4.9 | Synthetic female-like speech, on target |
| clean-speech-male | vocal | nothing | nothing | right |  | Synthetic male-like speech, on target |
| clean-sung-sustained | vocal | nothing | boom, mud | false alarm | boom 3.3, mud 4.4 | Sustained sung vowels with vibrato |
| clean-whistle-pure-tone | vocal | nothing | nothing | right |  | A pure whistled tone with vibrato. A soft flag is acceptable |
| clipping-distorted | vocal | clipping | boom, clipping, mud | false alarm | clipping 0.0, boom 3.3, mud 3.3 | Speech turned up and hard clipped |
| crackle-pops-and-clicks | vocal | crackle | crackle, hiss, sibilance | false alarm | crackle 0.1, hiss 4.2, sibilance 5.9 | Quiet speech with clicks, like a bad cable |
| feedback-1200Hz-over-band | full | feedback | feedback (soft: possible_feedback) | right | feedback 7.5 | Tone at 1200 Hz building up over a band |
| feedback-250Hz-over-speech | vocal | feedback | feedback, mud | false alarm | feedback 7.6, mud 11.1 | Tone at 250.0 Hz building up over speech |
| feedback-3000Hz-over-speech | vocal | feedback | feedback (soft: possible_feedback) | right | feedback 6.3 | Tone at 3000.0 Hz building up over speech |
| feedback-8000Hz-over-speech | vocal | feedback | feedback, hiss, sibilance (soft: possible_feedback) | false alarm | feedback 6.2, sibilance 9.8, hiss 11.3 | Tone at 8000.0 Hz building up over speech |
| feedback-fast-2500Hz-over-speech | vocal | feedback | nothing (soft: possible_feedback) | missed |  | Tone at 2500.0 Hz building up over speech |
| feedback-slow-1600Hz-over-speech | vocal | feedback | feedback (soft: possible_feedback) | right | feedback 12.2 | Tone at 1600.0 Hz building up over speech |
| feedback-two-tones-800-and-3100 | vocal | feedback | feedback (soft: possible_feedback) | right | feedback 6.2 | Two tones, 800 Hz and 3100 Hz, building up. Only the first frequency is checked |
| hiss-high-frequency-noise | vocal | hiss | hiss | right | hiss 4.2 | Speech with a noisy microphone |
| hum-50Hz | vocal | hum | boom, mud | missed and false alarm | boom 3.3, mud 3.3 | 50 Hz mains hum and harmonics under speech, the hum about 12 dB below the voice |
| hum-60Hz | vocal | hum | boom | missed and false alarm | boom 3.3 | 60 Hz mains hum and harmonics under speech, the hum about 12 dB below the voice |
| hum-alone-50Hz-no-speech | vocal | hum | boom, hum, mud (soft: possible_feedback) | false alarm | hum 2.8, boom 3.3, mud 3.3 | 50 Hz hum and harmonics with nothing else playing, like a plugged-in but silent channel |
| muddy-320Hz | vocal | mud | mud | right | mud 3.3 | Speech with 11 dB too much at 320 Hz |
| rumble-alone-no-speech | vocal | rumble | boom, rumble, sibilance | false alarm | rumble 2.5, boom 3.3, sibilance 3.3 | Low rumble below 55 Hz with nothing else playing |
| rumble-below-60Hz | vocal | rumble | boom, mud | missed and false alarm | boom 3.3, mud 3.3 | Speech with stage rumble or handling noise |
| sibilant-5k-to-9k | vocal | sibilance | nothing | missed |  | Speech with harsh S sounds, 5 to 9 kHz |
| silent-dead-channel | vocal | silent | silent | right | silent 6.1 | Nothing at all, like a muted or unplugged channel |
| very-quiet-speech | vocal | quiet | quiet | right | quiet 6.1 | Speech at -66 dBFS, far too quiet |

## What went wrong, with the app's own words

### boomy-140Hz (false alarm)
Really happening: boom. Flagged: boom, mud.
- FALSE ALARM at +3.3 s: Mud. 6 dB too much around 200 to 500 Hz, strongest near 268 Hz. On the mixer: cut about 3 dB at 268 Hz, Q 1.2, using EQ band 1 on ch01. Check the microphone is not too close (proximity effect).

### clean-flute-like-sustained (false alarm)
Really happening: nothing. Flagged: sibilance.
- FALSE ALARM at +13.8 s: Sibilance. 12 dB too much at 5 to 9 kHz, strongest near 6.0 kHz (harsh S and T sounds). On the mixer: cut about 3 dB at 6.0 kHz, Q 2, using EQ band 1 on ch01. Moving the microphone slightly off axis helps more than EQ.

### clean-organ-held-note (false alarm)
Really happening: nothing. Flagged: mud, sibilance.
- FALSE ALARM at +3.3 s: Mud. 40 dB too much around 200 to 500 Hz, strongest near 222 Hz. On the mixer: cut about 3 dB at 222 Hz, Q 1.2, using EQ band 1 on ch01. Check the microphone is not too close (proximity effect).
- FALSE ALARM at +18.9 s: Sibilance. 11 dB too much at 5 to 9 kHz, strongest near 5.0 kHz (harsh S and T sounds). On the mixer: cut about 3 dB at 5.0 kHz, Q 2, using EQ band 1 on ch01. Moving the microphone slightly off axis helps more than EQ.

### clean-speech-female (false alarm)
Really happening: nothing. Flagged: boom, mud.
- FALSE ALARM at +3.3 s: Boom. 7 dB too much low energy (80 to 200 Hz), strongest near 180 Hz. On the mixer: cut about 3 to 4 dB at 180 Hz, Q 1.5, using EQ band 1 on ch01. If this is not a bass instrument, also raise the low cut to 100 Hz.
- FALSE ALARM at +4.9 s: Mud. 6 dB too much around 200 to 500 Hz, strongest near 250 Hz. On the mixer: cut about 3 dB at 250 Hz, Q 1.2, using EQ band 1 on ch01. Check the microphone is not too close (proximity effect).

### clean-sung-sustained (false alarm)
Really happening: nothing. Flagged: boom, mud.
- FALSE ALARM at +3.3 s: Boom. 12 dB too much low energy (80 to 200 Hz), strongest near 187 Hz. On the mixer: cut about 3 to 4 dB at 187 Hz, Q 1.5, using EQ band 1 on ch01. If this is not a bass instrument, also raise the low cut to 100 Hz.
- FALSE ALARM at +4.4 s: Mud. 13 dB too much around 200 to 500 Hz, strongest near 218 Hz. On the mixer: cut about 3 dB at 218 Hz, Q 1.2, using EQ band 1 on ch01. Check the microphone is not too close (proximity effect).

### clipping-distorted (false alarm)
Really happening: clipping. Flagged: boom, clipping, mud.
- FALSE ALARM at +3.3 s: Boom. 7 dB too much low energy (80 to 200 Hz), strongest near 134 Hz. On the mixer: cut about 3 to 4 dB at 134 Hz, Q 1.5, using EQ band 1 on ch01. If this is not a bass instrument, also raise the low cut to 100 Hz.
- FALSE ALARM at +3.3 s: Mud. 6 dB too much around 200 to 500 Hz, strongest near 268 Hz. On the mixer: cut about 3 dB at 268 Hz, Q 1.2, using EQ band 1 on ch01. Check the microphone is not too close (proximity effect).

### crackle-pops-and-clicks (false alarm)
Really happening: crackle. Flagged: crackle, hiss, sibilance.
- FALSE ALARM at +4.2 s: Hiss / noisy microphone. A lot of energy at high frequencies, like hiss. A noisy or cheap microphone, a high gain setting or a bad cable.
- FALSE ALARM at +5.9 s: Sibilance. 8 dB too much at 5 to 9 kHz, strongest near 5.1 kHz (harsh S and T sounds). On the mixer: cut about 3 dB at 5.1 kHz, Q 2, using EQ band 1 on ch01. Moving the microphone slightly off axis helps more than EQ.

### feedback-250Hz-over-speech (false alarm)
Really happening: feedback. Flagged: feedback, mud.
- FALSE ALARM at +11.1 s: Mud. 16 dB too much around 200 to 500 Hz, strongest near 250 Hz. On the mixer: cut about 3 dB at 250 Hz, Q 1.2, using EQ band 1 on ch01. Check the microphone is not too close (proximity effect).

### feedback-8000Hz-over-speech (false alarm)
Really happening: feedback. Flagged: feedback, hiss, sibilance.
- FALSE ALARM at +9.8 s: Sibilance. 30 dB too much at 5 to 9 kHz, strongest near 8.0 kHz (harsh S and T sounds). On the mixer: cut about 3 dB at 8.0 kHz, Q 2, using EQ band 1 on ch01. Moving the microphone slightly off axis helps more than EQ.
- FALSE ALARM at +11.3 s: Hiss / noisy microphone. A lot of energy at high frequencies, like hiss. A noisy or cheap microphone, a high gain setting or a bad cable.

### feedback-fast-2500Hz-over-speech (missed)
Really happening: feedback. Flagged: nothing.
- MISSED: feedback

### hum-50Hz (missed and false alarm)
Really happening: hum. Flagged: boom, mud.
- FALSE ALARM at +3.3 s: Boom. 7 dB too much low energy (80 to 200 Hz), strongest near 134 Hz. On the mixer: cut about 3 to 4 dB at 134 Hz, Q 1.5, using EQ band 1 on ch01. If this is not a bass instrument, also raise the low cut to 100 Hz.
- FALSE ALARM at +3.3 s: Mud. 6 dB too much around 200 to 500 Hz, strongest near 268 Hz. On the mixer: cut about 3 dB at 268 Hz, Q 1.2, using EQ band 1 on ch01. Check the microphone is not too close (proximity effect).
- MISSED: hum

### hum-60Hz (missed and false alarm)
Really happening: hum. Flagged: boom.
- FALSE ALARM at +3.3 s: Boom. 7 dB too much low energy (80 to 200 Hz), strongest near 134 Hz. On the mixer: cut about 3 to 4 dB at 134 Hz, Q 1.5, using EQ band 1 on ch01. If this is not a bass instrument, also raise the low cut to 100 Hz.
- MISSED: hum

### hum-alone-50Hz-no-speech (false alarm)
Really happening: hum. Flagged: boom, hum, mud.
- FALSE ALARM at +3.3 s: Boom. 44 dB too much low energy (80 to 200 Hz), strongest near 100 Hz. On the mixer: cut about 3 to 4 dB at 100 Hz, Q 1.5, using EQ band 1 on ch01. If this is not a bass instrument, also raise the low cut to 100 Hz.
- FALSE ALARM at +3.3 s: Mud. 31 dB too much around 200 to 500 Hz, strongest near 200 Hz. On the mixer: cut about 3 dB at 200 Hz, Q 1.2, using EQ band 1 on ch01. Check the microphone is not too close (proximity effect).

### rumble-alone-no-speech (false alarm)
Really happening: rumble. Flagged: boom, rumble, sibilance.
- FALSE ALARM at +3.3 s: Boom. 7 dB too much low energy (80 to 200 Hz), strongest near 81 Hz. On the mixer: cut about 3 to 4 dB at 81 Hz, Q 1.5, using EQ band 1 on ch01. If this is not a bass instrument, also raise the low cut to 100 Hz.
- FALSE ALARM at +3.3 s: Sibilance. 11 dB too much at 5 to 9 kHz, strongest near 6.8 kHz (harsh S and T sounds). On the mixer: cut about 3 dB at 6.8 kHz, Q 2, using EQ band 1 on ch01. Moving the microphone slightly off axis helps more than EQ.

### rumble-below-60Hz (missed and false alarm)
Really happening: rumble. Flagged: boom, mud.
- FALSE ALARM at +3.3 s: Boom. 7 dB too much low energy (80 to 200 Hz), strongest near 134 Hz. On the mixer: cut about 3 to 4 dB at 134 Hz, Q 1.5, using EQ band 1 on ch01. If this is not a bass instrument, also raise the low cut to 100 Hz.
- FALSE ALARM at +3.3 s: Mud. 6 dB too much around 200 to 500 Hz, strongest near 268 Hz. On the mixer: cut about 3 dB at 268 Hz, Q 1.2, using EQ band 1 on ch01. Check the microphone is not too close (proximity effect).
- MISSED: rumble

### sibilant-5k-to-9k (missed)
Really happening: sibilance. Flagged: nothing.
- MISSED: sibilance

## Soft flags

These are "Possible feedback" flags. They ask the person to decide, so they are not counted as errors. A held note can cause one.

- clean-organ-held-note: Possible feedback at 1102 Hz (+7.1 s); Possible feedback at 1318 Hz (+7.1 s); Possible feedback at 1541 Hz (+7.1 s)
- feedback-1200Hz-over-band: Possible feedback at 1201 Hz (+13.2 s)
- feedback-3000Hz-over-speech: Possible feedback at 3000 Hz (+13.7 s)
- feedback-8000Hz-over-speech: Possible feedback at 7998 Hz (+11.9 s)
- feedback-fast-2500Hz-over-speech: Possible feedback at 2502 Hz (+10.7 s)
- feedback-slow-1600Hz-over-speech: Possible feedback at 1600 Hz (+17.7 s)
- feedback-two-tones-800-and-3100: Possible feedback at 803 Hz (+13.3 s); Possible feedback at 3100 Hz (+13.7 s)
- hum-alone-50Hz-no-speech: Possible feedback at 152 Hz (+7.3 s)

## What Sound Check would suggest for the tone

- boomy-140Hz: cut 141 Hz -6.0 dB, cut 283 Hz -4.5 dB, cut 2263 Hz -2.6 dB, boost 4032 Hz 4.0 dB, boost 224 Hz 2.5 dB
- clean-band-full-mix: cut 200 Hz -1.8 dB
- clean-flute-like-sustained: cut 800 Hz -6.0 dB, cut 10159 Hz -6.0 dB, cut 1796 Hz -6.0 dB, boost 400 Hz 2.8 dB
- clean-organ-held-note: cut 224 Hz -6.0 dB, cut 449 Hz -6.0 dB, cut 898 Hz -6.0 dB, boost 317 Hz 4.0 dB, boost 126 Hz 4.0 dB
- clean-speech-female: cut 224 Hz -5.9 dB, cut 504 Hz -3.0 dB, cut 2540 Hz -2.3 dB, boost 4525 Hz 4.0 dB, boost 1425 Hz 3.4 dB
- clean-speech-male: cut 2263 Hz -2.3 dB, cut 141 Hz -2.3 dB, cut 504 Hz -1.9 dB, boost 4032 Hz 4.0 dB, boost 178 Hz 3.0 dB
- clean-sung-sustained: cut 200 Hz -6.0 dB, cut 635 Hz -4.9 dB, cut 2263 Hz -2.6 dB, boost 5702 Hz 4.0 dB, boost 1600 Hz 3.5 dB
- clean-whistle-pure-tone: cut 1270 Hz -6.0 dB, cut 10159 Hz -6.0 dB, cut 5080 Hz -3.2 dB, boost 252 Hz 3.4 dB, boost 126 Hz 1.9 dB, hpf 100 Hz 0 dB
- clipping-distorted: cut 283 Hz -5.9 dB, cut 141 Hz -4.5 dB, cut 898 Hz -2.6 dB, boost 200 Hz 4.0 dB, boost 1425 Hz 3.2 dB
- crackle-pops-and-clicks: cut 10159 Hz -6.0 dB, cut 5080 Hz -3.8 dB, boost 224 Hz 2.0 dB, hpf 100 Hz 0 dB
- feedback-1200Hz-over-band: cut 1270 Hz -6.0 dB, boost 252 Hz 1.9 dB, boost 1425 Hz 1.6 dB
- feedback-250Hz-over-speech: cut 252 Hz -6.0 dB, cut 2016 Hz -2.4 dB, cut 112 Hz -1.9 dB, boost 4032 Hz 4.0 dB, boost 449 Hz 2.0 dB
- feedback-3000Hz-over-speech: cut 2851 Hz -6.0 dB, cut 159 Hz -2.3 dB, cut 317 Hz -1.8 dB, boost 4032 Hz 4.0 dB, boost 449 Hz 2.0 dB
- feedback-8000Hz-over-speech: cut 8063 Hz -6.0 dB, cut 2016 Hz -2.2 dB, cut 159 Hz -2.1 dB, boost 4032 Hz 4.0 dB, boost 449 Hz 2.1 dB
- feedback-fast-2500Hz-over-speech: cut 2263 Hz -6.0 dB, cut 159 Hz -2.4 dB, cut 317 Hz -1.9 dB, boost 4032 Hz 4.0 dB, boost 449 Hz 2.0 dB
- feedback-slow-1600Hz-over-speech: cut 1600 Hz -6.0 dB, cut 159 Hz -2.1 dB, boost 4032 Hz 4.0 dB, boost 449 Hz 2.1 dB
- feedback-two-tones-800-and-3100: cut 800 Hz -6.0 dB, cut 2851 Hz -6.0 dB, cut 159 Hz -1.9 dB, boost 4032 Hz 4.0 dB, boost 449 Hz 2.3 dB
- hiss-high-frequency-noise: cut 10159 Hz -6.0 dB, cut 283 Hz -4.2 dB, cut 141 Hz -3.9 dB, boost 4032 Hz 4.0 dB, boost 200 Hz 3.7 dB
- hum-50Hz: cut 283 Hz -4.7 dB, cut 141 Hz -4.7 dB, cut 2263 Hz -2.9 dB, boost 4032 Hz 4.0 dB, boost 224 Hz 2.7 dB, hpf 100 Hz 0 dB
- hum-60Hz: cut 283 Hz -4.7 dB, cut 141 Hz -4.4 dB, cut 2263 Hz -2.9 dB, boost 4032 Hz 4.0 dB, boost 1425 Hz 2.1 dB, hpf 100 Hz 0 dB
- hum-alone-50Hz-no-speech: cut 100 Hz -6.0 dB, cut 200 Hz -6.0 dB, cut 10159 Hz -6.0 dB, boost 400 Hz 2.7 dB, boost 800 Hz 1.7 dB, hpf 100 Hz 0 dB
- muddy-320Hz: cut 283 Hz -6.0 dB, cut 141 Hz -3.9 dB, cut 2263 Hz -2.2 dB, boost 4032 Hz 4.0 dB, boost 200 Hz 2.7 dB
- rumble-alone-no-speech: The signal is too quiet to judge.
- rumble-below-60Hz: cut 283 Hz -4.8 dB, cut 141 Hz -4.5 dB, cut 2263 Hz -3.0 dB, boost 4032 Hz 4.0 dB, boost 200 Hz 3.3 dB, hpf 100 Hz 0 dB
- sibilant-5k-to-9k: cut 283 Hz -3.8 dB, cut 141 Hz -3.6 dB, cut 8063 Hz -2.9 dB, boost 4032 Hz 4.0 dB, boost 200 Hz 3.9 dB
- silent-dead-channel: The signal is too quiet to judge.
- very-quiet-speech: The signal is too quiet to judge.
