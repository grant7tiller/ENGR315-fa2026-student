"""
CULMINATING ASSIGNMENT 3: Musical Note Detection

Create a program which detects the note being played from the given audio file based on its frequency.
It is up to you to employ an appropriate methodology to process the audio signal and detect the note.
The relevant data file is named "Guitar-note-1.wav" and is located in data > musical-notes.
In the same directory, we also provide a reference for the corresponding frequencies of each note.

Your code needs to be successful as well as sufficiently commented/documented to receive full credit.
We have provided a possible method for converting the .wav file to usable data below.
All file paths need to be relative and execute from this file's directory;
the Visual Studio Code setting "Python > Terminal: Execute in File Dir"
must be enabled in File > Preferences > Settings.

See Canvas for additional requirements.

Method:
  Processing - convert to mono, remove DC offset, normalize, then a zero-phase
               Butterworth band-pass filter (60-5000 Hz) removes low rumble and
               high-frequency noise while keeping the note and its harmonics.
  Detection  - FFT of the processed signal, then a Harmonic Product Spectrum (HPS)
               finds the fundamental frequency (a guitar's 2nd harmonic is often
               louder than the fundamental, so the tallest FFT peak can be an
               octave too high). The frequency is matched to the closest note in
               note-frequencies-reference.csv.
"""

import glob
import os
import numpy as np
import matplotlib.pyplot as plt
from scipy.io import wavfile
from scipy.signal import butter, sosfiltfilt

# Settings: relative paths (from this file's folder), files to analyze, and filter/search ranges
DATA_DIR = "../../data/musical-notes/"
FILES = sorted(os.path.basename(p) for p in glob.glob(DATA_DIR + "*.wav"))  # every recording in the folder
PLOT_FILE = "Guitar-note-1.wav"      # file used for the Task 1 & 2 plots (change to analyze another recording)
BAND = (60.0, 5000.0)                # Hz, band-pass filter cutoffs
F0_RANGE = (60.0, 1500.0)            # Hz, search range for the fundamental (all guitar notes)
NUM_HARMONICS = 5                    # harmonics combined in the HPS
NUM_PERIODS = 5                      # periods shown in the Task 2 plot

# Load note reference: skip the "Note,Frequency" and "Name,Hz" header rows;
# comments=None so the "#" in sharp notes (e.g. A#4) isn't read as a comment
ref = np.genfromtxt(DATA_DIR + "note-frequencies-reference.csv", delimiter=",",
                    skip_header=2, dtype=None, encoding="utf-8", comments=None)
ref_notes = np.array([row[0] for row in ref])
ref_freqs = np.array([float(row[1]) for row in ref])


def load_wav(path):
    """Read a WAV file -> sample rate, mono signal normalized to [-1, 1] with DC removed."""
    sample_rate, data = wavfile.read(path)
    signal = data.astype(np.float64)
    if signal.ndim > 1:                       # stereo -> mono
        signal = signal.mean(axis=1)
    signal -= signal.mean()                   # remove DC offset
    return sample_rate, signal / np.max(np.abs(signal))


def process(signal, sample_rate, low, high):
    """Band-pass filter (4th-order Butterworth). sosfiltfilt runs it forward and
    backward so there is no phase shift (processed wave lines up with the original)."""
    sos = butter(4, [low, high], btype="bandpass", fs=sample_rate, output="sos")
    return sosfiltfilt(sos, signal)


def find_fundamental(signal, sample_rate):
    """FFT + Harmonic Product Spectrum -> fundamental frequency (Hz), plus spectrum for plotting."""
    # FFT: Hann window reduces spectral leakage; keep magnitude of positive frequencies
    spectrum = np.abs(np.fft.rfft(signal * np.hanning(len(signal))))
    freqs = np.fft.rfftfreq(len(signal), d=1 / sample_rate)

    # HPS: downsample the spectrum by 1..N and combine so harmonics 2f, 3f, ... stack
    # on the fundamental f. Logs are added (same as multiplying) to avoid huge numbers.
    log_spec = np.log(spectrum + 1e-12)
    n = len(spectrum) // NUM_HARMONICS
    log_hps = sum(log_spec[::h][:n] for h in range(1, NUM_HARMONICS + 1))

    # Strongest HPS bin within the guitar range = fundamental
    idx = np.where((freqs[:n] >= F0_RANGE[0]) & (freqs[:n] <= F0_RANGE[1]))[0]
    k = idx[np.argmax(log_hps[idx])]

    # Refine: snap to the nearby spectrum max, then fit a parabola through 3 bins
    # to estimate the true peak location between bins
    k = k - 2 + np.argmax(spectrum[k - 2:k + 3])
    a, b, c = log_spec[k - 1], log_spec[k], log_spec[k + 1]
    f0 = (k + 0.5 * (a - c) / (a - 2 * b + c)) * (freqs[1] - freqs[0])
    return f0, freqs, spectrum


def match_note(f0):
    """Closest reference note. Compared on a log2 scale because notes are spaced by
    frequency ratios (each semitone = x2^(1/12)), not by equal Hz steps."""
    i = np.argmin(np.abs(np.log2(ref_freqs / f0)))
    return ref_notes[i], ref_freqs[i]


# Task 3: detect the note for every recording and print a results table
results = {}
print(f"{'File':<20}{'Detected Freq (Hz)':>20}{'Note':>8}{'Ref Freq (Hz)':>16}{'Error (cents)':>16}")
print("-" * 80)
for name in FILES:
    sr, raw = load_wav(DATA_DIR + name)
    processed = process(raw, sr, *BAND)
    f0, freqs, spectrum = find_fundamental(processed, sr)
    note, note_freq = match_note(f0)
    # Error in cents (1/100 of a semitone); neighboring notes are 100 cents apart,
    # so an error well under 50 cents means the note match is unambiguous
    cents = 1200 * np.log2(f0 / note_freq)
    results[name] = (sr, raw, processed, f0, note, freqs, spectrum)
    print(f"{name:<20}{f0:>20.2f}{note:>8}{note_freq:>16.2f}{cents:>+16.1f}")

# Data for the report plots
sr, raw, processed, f0, note, freqs, spectrum = results[PLOT_FILE]
t = np.arange(len(raw)) / sr

# Task 1: full-duration time-domain plot of the original signal
plt.figure(figsize=(10, 4))
plt.plot(t, raw, lw=0.5, label="Original signal")
plt.title(f"Task 1: {PLOT_FILE} Audio Signal (Full Duration)")
plt.xlabel("Time (s)")
plt.ylabel("Normalized Amplitude")
plt.legend()
plt.tight_layout()
plt.savefig("task1_time_domain.png", dpi=200)

# Task 2a: zoom in on a few periods during the sustained part of the note
# (start 0.1 s after the loudest point to skip the pluck attack)
start = np.argmax(np.abs(raw)) + int(0.1 * sr)
stop = start + int(NUM_PERIODS * sr / f0)
fundamental = process(raw, sr, 0.8 * f0, 1.2 * f0)   # isolated fundamental, for reference
fig, (ax1, ax2) = plt.subplots(2, 1, figsize=(10, 7))
ax1.plot(t[start:stop], raw[start:stop], label="Original")
ax1.plot(t[start:stop], processed[start:stop], "--", label="Processed (band-pass 60-5000 Hz)")
ax1.plot(t[start:stop], fundamental[start:stop], ":", lw=2, label=f"Fundamental only ({f0:.1f} Hz)")
ax1.set(title=f"Task 2: {PLOT_FILE}, {NUM_PERIODS} Periods (Original vs. Processed)",
        xlabel="Time (s)", ylabel="Normalized Amplitude")
ax1.legend(loc="upper right")

# Task 2b: spectrum of the processed signal with the fundamental and harmonics marked
show = freqs <= 6 * f0
ax2.plot(freqs[show], spectrum[show], lw=0.8, label="Processed signal spectrum")
ax2.axvline(f0, color="r", ls="--", label=f"Fundamental: {note} ({f0:.1f} Hz)")
for h in range(2, 6):
    ax2.axvline(h * f0, color="gray", ls=":", lw=1, label="Harmonics" if h == 2 else None)
ax2.set(title=f"Task 2: {PLOT_FILE} Frequency Spectrum", xlabel="Frequency (Hz)", ylabel="Magnitude")
ax2.legend(loc="upper right")
plt.tight_layout()
plt.savefig("task2_processed.png", dpi=200)
plt.show()