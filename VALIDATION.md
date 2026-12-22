# Sound Check: validation of the level and spectrum engine

Run it yourself: `python3 validate.py` (needs Python, numpy, scipy and Node). It prints PASS or FAIL for each line below.

## What this proves, and what it does not

This is a **numerical self-check of the maths**. The engine is run on known test signals, and its answers are compared with independent references:

1. The A and C weighting curves against the published IEC 61672 table values.
2. Broadband levels (Z, A, C) against a whole-signal reference worked out separately with scipy.
3. The 31 one-third-octave bands of pink noise against a scipy Butterworth filter bank.
4. The calibration arithmetic, and the optional microphone correction file.
5. The Mac engine (Python) against the phone engine (JavaScript) on identical audio.
6. Loudness: ITU-R BS.1770-4 K-weighting, momentary (400 ms), short-term (3 s) and gated integrated LUFS, and 4x oversampled true peak, in both engines, against a separate scipy reference. The table shows these in LUFS and dBTP, and the allowed difference is 0.15 LU (0.25 dB for true peak).

It does **not** prove how a particular microphone, sound card, mixer or phone behaves. It has **not** been compared with REW, a reference microphone or a Class 1/2 sound level meter. Before relying on dB SPL for a legal noise limit, check it against a calibrated sound level meter on your own equipment.

## How the engine measures

- Audio is analysed 20 times a second, with overlapping frames.
- Averaging is done in the power domain (not by averaging dB values), with a set time: 1, 3, 10 or 30 seconds, or since restart.
- The live trace responds in 50 ms, 125 ms (Fast) or 1 s (Slow).
- The graph uses an 8192-point analysis. The low bands below 400 Hz come from a 32768-point analysis, so 20 to 80 Hz is measured properly.
- Levels are RMS values. A sine wave at 1 kHz that is -20 dBFS RMS reads -20.0 dB FS. With a calibrator the same tone reads in dB SPL.
- Weighting uses the IEC 61672 formulas for A and C. Levels cover 10 Hz to 20 kHz.
- Loudness (LUFS) follows ITU-R BS.1770-4 and EBU R128: K-weighting, 400 ms blocks every 100 ms, absolute gate at -70 LUFS and a relative gate 10 LU below. It is relative to digital full scale, so it needs no SPL calibration. True peak uses 4x oversampling. Phase correlation is measured over the last 100 ms.
- LAeq over 15 minutes is a true energy average of the last 15 minutes, built from one-second blocks.
- Calibration: the offset is the calibrator level minus the measured 1 kHz band. It is stored in the browser or app and applied to every reading.

## Known limits

- The A-weighted levels have the accuracy of the microphone and the soundcard in front of them. Phone and laptop microphones usually have automatic gain control and noise reduction switched on by the system. Sound Check asks the browser to switch these off, but not every device obeys.
- The 3 dB difference between a sine wave's peak and RMS level is built in: a calibrator tone of 94 dB SPL reads 94, not 97.
- The Fast response is an average over 125 ms of the spectrum, not an analogue-style detector. Differences from a hardware meter on very short sounds are expected.

## Results

| Check | Engine | Reference | Allowed difference | Result |
|---|---|---|---|---|
| A weighting at 63 Hz | -26.22 | -26.20 | 0.2 dB | pass |
| A weighting at 125 Hz | -16.19 | -16.10 | 0.2 dB | pass |
| A weighting at 250 Hz | -8.67 | -8.60 | 0.2 dB | pass |
| A weighting at 500 Hz | -3.25 | -3.20 | 0.2 dB | pass |
| A weighting at 1000 Hz | 0.00 | 0.00 | 0.2 dB | pass |
| A weighting at 2000 Hz | 1.20 | 1.20 | 0.2 dB | pass |
| A weighting at 4000 Hz | 0.96 | 1.00 | 0.2 dB | pass |
| A weighting at 8000 Hz | -1.15 | -1.10 | 0.2 dB | pass |
| A weighting at 16000 Hz | -6.71 | -6.60 | 0.2 dB | pass |
| C weighting at 63 Hz | -0.82 | -0.80 | 0.2 dB | pass |
| C weighting at 125 Hz | -0.17 | -0.20 | 0.2 dB | pass |
| C weighting at 250 Hz | -0.00 | 0.00 | 0.2 dB | pass |
| C weighting at 1000 Hz | -0.00 | 0.00 | 0.2 dB | pass |
| C weighting at 4000 Hz | -0.83 | -0.80 | 0.2 dB | pass |
| C weighting at 8000 Hz | -3.05 | -3.00 | 0.2 dB | pass |
| C weighting at 16000 Hz | -8.64 | -8.50 | 0.2 dB | pass |
| sine 1 kHz -20 dBFS: LZ (fast) vs reference | -20.00 | -20.00 | 0.25 dB | pass |
| sine 1 kHz -20 dBFS: LA (fast) vs reference | -20.00 | -20.00 | 0.25 dB | pass |
| sine 1 kHz -20 dBFS: LC (fast) vs reference | -20.00 | -20.00 | 0.25 dB | pass |
| sine 1 kHz -20 dBFS: LAeq since start vs reference | -20.00 | -20.00 | 0.25 dB | pass |
| sine 100 Hz -20 dBFS: LZ (fast) vs reference | -20.00 | -20.00 | 0.25 dB | pass |
| sine 100 Hz -20 dBFS: LA (fast) vs reference | -39.10 | -39.14 | 0.25 dB | pass |
| sine 100 Hz -20 dBFS: LC (fast) vs reference | -20.30 | -20.30 | 0.25 dB | pass |
| sine 100 Hz -20 dBFS: LAeq since start vs reference | -39.10 | -39.14 | 0.25 dB | pass |
| sine 8 kHz -20 dBFS: LZ (fast) vs reference | -20.00 | -20.00 | 0.25 dB | pass |
| sine 8 kHz -20 dBFS: LA (fast) vs reference | -21.10 | -21.15 | 0.25 dB | pass |
| sine 8 kHz -20 dBFS: LC (fast) vs reference | -23.10 | -23.05 | 0.25 dB | pass |
| sine 8 kHz -20 dBFS: LAeq since start vs reference | -21.20 | -21.15 | 0.25 dB | pass |
| pink noise -18 dBFS: LZ (fast) vs reference | -20.30 | -20.16 | 1.0 dB | pass |
| pink noise -18 dBFS: LA (fast) vs reference | -23.50 | -23.40 | 1.0 dB | pass |
| pink noise -18 dBFS: LC (fast) vs reference | -21.70 | -21.60 | 1.0 dB | pass |
| pink noise -18 dBFS: LAeq since start vs reference | -23.40 | -23.40 | 0.3 dB | pass |
| two tones 250 Hz + 3 kHz: LZ (fast) vs reference | -22.00 | -22.04 | 0.25 dB | pass |
| two tones 250 Hz + 3 kHz: LA (fast) vs reference | -26.30 | -26.31 | 0.25 dB | pass |
| two tones 250 Hz + 3 kHz: LC (fast) vs reference | -22.10 | -22.13 | 0.25 dB | pass |
| two tones 250 Hz + 3 kHz: LAeq since start vs reference | -26.30 | -26.31 | 0.25 dB | pass |
| band 20 Hz (pink noise, 60 s average) | -36.70 | -37.84 | 1.5 dB | pass |
| band 25 Hz (pink noise, 60 s average) | -38.00 | -37.85 | 1.5 dB | pass |
| band 31.5 Hz (pink noise, 60 s average) | -39.00 | -37.90 | 1.5 dB | pass |
| band 40 Hz (pink noise, 60 s average) | -37.30 | -37.76 | 1.5 dB | pass |
| band 50 Hz (pink noise, 60 s average) | -38.00 | -37.93 | 1.5 dB | pass |
| band 63 Hz (pink noise, 60 s average) | -38.60 | -38.08 | 1.0 dB | pass |
| band 80 Hz (pink noise, 60 s average) | -37.60 | -37.73 | 1.0 dB | pass |
| band 100 Hz (pink noise, 60 s average) | -38.00 | -38.03 | 1.0 dB | pass |
| band 125 Hz (pink noise, 60 s average) | -38.20 | -37.94 | 1.0 dB | pass |
| band 160 Hz (pink noise, 60 s average) | -37.90 | -37.85 | 1.0 dB | pass |
| band 200 Hz (pink noise, 60 s average) | -37.80 | -37.86 | 1.0 dB | pass |
| band 250 Hz (pink noise, 60 s average) | -37.90 | -37.80 | 1.0 dB | pass |
| band 315 Hz (pink noise, 60 s average) | -38.00 | -37.89 | 1.0 dB | pass |
| band 400 Hz (pink noise, 60 s average) | -37.90 | -37.88 | 1.0 dB | pass |
| band 500 Hz (pink noise, 60 s average) | -38.20 | -37.91 | 1.0 dB | pass |
| band 630 Hz (pink noise, 60 s average) | -37.90 | -37.93 | 1.0 dB | pass |
| band 800 Hz (pink noise, 60 s average) | -37.90 | -37.89 | 1.0 dB | pass |
| band 1000 Hz (pink noise, 60 s average) | -38.00 | -37.89 | 1.0 dB | pass |
| band 1250 Hz (pink noise, 60 s average) | -37.90 | -37.87 | 1.0 dB | pass |
| band 1600 Hz (pink noise, 60 s average) | -38.00 | -37.91 | 1.0 dB | pass |
| band 2000 Hz (pink noise, 60 s average) | -37.90 | -37.86 | 1.0 dB | pass |
| band 2500 Hz (pink noise, 60 s average) | -38.00 | -37.87 | 1.0 dB | pass |
| band 3150 Hz (pink noise, 60 s average) | -37.90 | -37.88 | 1.0 dB | pass |
| band 4000 Hz (pink noise, 60 s average) | -37.90 | -37.85 | 1.0 dB | pass |
| band 5000 Hz (pink noise, 60 s average) | -37.90 | -37.88 | 1.0 dB | pass |
| band 6300 Hz (pink noise, 60 s average) | -37.90 | -37.89 | 1.0 dB | pass |
| band 8000 Hz (pink noise, 60 s average) | -37.90 | -37.88 | 1.0 dB | pass |
| band 10000 Hz (pink noise, 60 s average) | -37.90 | -37.86 | 1.0 dB | pass |
| band 12500 Hz (pink noise, 60 s average) | -37.90 | -37.86 | 1.0 dB | pass |
| band 16000 Hz (pink noise, 60 s average) | -37.90 | -37.88 | 1.0 dB | pass |
| band 20000 Hz (pink noise, 60 s average) | -37.90 | -38.43 | 1.0 dB | pass |
| calibrator offset (expect 120) | 120.00 | 120.00 | 0.1 dB | pass |
| 104 dB SPL tone after calibration | 104.00 | 104.00 | 0.1 dB | pass |
| mic correction file (+6 dB at 300 Hz to 3 kHz removed) | -32.00 | -32.00 | 0.15 dB | pass |
| Python vs phone engine: zf | -20.20 | -20.20 | 0.15 dB | pass |
| Python vs phone engine: af | -24.10 | -24.10 | 0.15 dB | pass |
| Python vs phone engine: cf | -20.80 | -20.80 | 0.15 dB | pass |
| Python vs phone engine: zeq | -20.10 | -20.10 | 0.15 dB | pass |
| Python vs phone engine: aeq | -24.10 | -24.10 | 0.15 dB | pass |
| Python vs phone engine: ceq | -20.70 | -20.70 | 0.15 dB | pass |
| Python vs phone engine: aeq15 | -24.10 | -24.10 | 0.15 dB | pass |
| Python vs phone engine: amax | -23.80 | -23.80 | 0.15 dB | pass |
| Python vs phone engine: peak | -6.80 | -6.80 | 0.15 dB | pass |
| Python vs phone engine: b1k | -38.80 | -38.80 | 0.15 dB | pass |
| Python vs phone engine: worst of 31 averaged bands | 0.00 | 0.00 | 0.15 dB | pass |
| Loudness mono: momentary LUFS | -20.40 | -20.40 | 0.15 dB | pass |
| Loudness mono: short-term LUFS | -20.40 | -20.37 | 0.15 dB | pass |
| Loudness mono: integrated LUFS | -20.30 | -20.33 | 0.15 dB | pass |
| Loudness mono: true peak dBTP | -6.80 | -6.82 | 0.25 dB | pass |
| Loudness stereo: momentary LUFS | -19.10 | -19.06 | 0.15 dB | pass |
| Loudness stereo: short-term LUFS | -19.00 | -19.03 | 0.15 dB | pass |
| Loudness stereo: integrated LUFS | -19.00 | -18.99 | 0.15 dB | pass |
| Loudness stereo: true peak dBTP | -6.80 | -6.82 | 0.25 dB | pass |
| Loudness phone engine: momentary LUFS | -20.40 | -20.40 | 0.15 dB | pass |
| Loudness phone engine: short-term LUFS | -20.40 | -20.37 | 0.15 dB | pass |
| Loudness phone engine: integrated LUFS | -20.30 | -20.33 | 0.15 dB | pass |
| Loudness phone engine: true peak dBTP | -6.80 | -6.82 | 0.25 dB | pass |
