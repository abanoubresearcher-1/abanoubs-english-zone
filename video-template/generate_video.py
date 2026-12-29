#!/usr/bin/env python3
"""
Midnight Teal Educational Video Generator — Abanoub Wagdy's Zone

Generates 9:16 (1080x1920, 30 FPS, H.264 MP4) educational English expression
videos from a simple JSON episode file using:
  - Midnight Teal visual identity (#17191D bg, #FFFFFF Arabic, #19D3C5 English)
  - Playwright + Google Fonts (Cairo Bold + Montserrat ExtraBold)
  - Kokoro v1.0 local neural TTS for natural English pronunciation
  - FFmpeg H.264 High / AAC 48kHz broadcast-ready export
"""

import argparse
import json
import os
import shutil
import subprocess
import sys
import tempfile
import urllib.request
import wave
from pathlib import Path

import numpy as np
import soundfile as sf
from kokoro_onnx import Kokoro
from PIL import Image
from playwright.sync_api import sync_playwright

# Official Midnight Teal Palette (Abanoub Wagdy's Zone)
BG_HEX = "#17191D"
BG_RGB = np.array([0x17, 0x19, 0x1D], dtype=np.uint8)
ARABIC_HEX = "#FFFFFF"
ENGLISH_HEX = "#19D3C5"

WIDTH = 1080
HEIGHT = 1920
FPS = 30
SR = 48000

KOKORO_BASE_URL = "https://github.com/thewh1teagle/kokoro-onnx/releases/download/model-files-v1.0"
KOKORO_MODEL_FILE = "kokoro-v1.0.onnx"
KOKORO_VOICES_FILE = "voices-v1.0.bin"

HTML_TEMPLATE = """<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="UTF-8" />
<link rel="preconnect" href="https://fonts.googleapis.com" />
<link rel="preconnect" href="https://fonts.gstatic.com" crossorigin />
<link href="https://fonts.googleapis.com/css2?family=Cairo:wght@700;800&family=Montserrat:wght@800;900&display=swap" rel="stylesheet" />
<style>
  * {
    margin: 0;
    padding: 0;
    box-sizing: border-box;
  }
  html, body {
    width: 1080px;
    height: 1920px;
    overflow: hidden;
    background: transparent;
    -webkit-font-smoothing: antialiased;
    -moz-osx-font-smoothing: grayscale;
    text-rendering: geometricPrecision;
  }
  .canvas {
    position: relative;
    width: 1080px;
    height: 1920px;
  }
  /* Locked baseline inside 9:16 mobile safe area (x: 110..970, y: 720..1240) */
  .ar-slot {
    position: absolute;
    left: 110px;
    width: 860px;
    top: 720px;
    height: 130px;
    display: flex;
    align-items: flex-end;
    justify-content: center;
    text-align: center;
  }
  .ar-text {
    font-family: 'Cairo', 'Noto Sans Arabic', sans-serif;
    font-weight: 700;
    font-size: 52px;
    line-height: 1.35;
    color: __ARABIC_HEX__;
    direction: rtl;
    unicode-bidi: isolate;
    text-wrap: balance;
  }
  .en-slot {
    position: absolute;
    left: 110px;
    width: 860px;
    top: 904px;
    display: flex;
    align-items: flex-start;
    justify-content: center;
    text-align: center;
  }
  .en-text {
    font-family: 'Montserrat', 'Inter', sans-serif;
    font-weight: 800;
    font-size: 76px;
    line-height: 1.18;
    letter-spacing: -0.012em;
    color: __ENGLISH_HEX__;
    direction: ltr;
    text-wrap: balance;
  }
</style>
</head>
<body>
  <div class="canvas">
    <div class="ar-slot"><div class="ar-text" lang="ar" dir="rtl">__AR_TEXT__</div></div>
    <div class="en-slot"><div class="en-text" lang="en" dir="ltr">__EN_TEXT__</div></div>
  </div>
</body>
</html>
"""


def ensure_kokoro_models(model_dir: Path) -> tuple[Path, Path]:
    model_dir.mkdir(parents=True, exist_ok=True)
    model_path = model_dir / KOKORO_MODEL_FILE
    voices_path = model_dir / KOKORO_VOICES_FILE
    for filename, dest in [(KOKORO_MODEL_FILE, model_path), (KOKORO_VOICES_FILE, voices_path)]:
        if not dest.exists() or dest.stat().st_size == 0:
            url = f"{KOKORO_BASE_URL}/{filename}"
            print(f"Downloading {filename} ...")
            urllib.request.urlretrieve(url, dest)
    return model_path, voices_path


def to_natural_spoken(english_text: str) -> str:
    """Convert uppercase display text to natural sentence case for clean TTS prosody."""
    s = english_text.strip()
    if s.isupper():
        s = s.lower()
        s = s[0].upper() + s[1:]
        for contraction in ["i'm", "i'll", "i've", "i'd", " i "]:
            s = s.replace(contraction, contraction.replace("i", "I"))
        if s.startswith("i "):
            s = "I " + s[2:]
    return s


def synthesize_voiceovers(items, audio_dir: Path, model_dir: Path, voice: str, speed: float):
    model_path, voices_path = ensure_kokoro_models(model_dir)
    kokoro = Kokoro(str(model_path), str(voices_path))
    wav_paths = []

    for idx, item in enumerate(items, start=1):
        spoken = item.get("spoken") or to_natural_spoken(item["en"])
        raw_wav = audio_dir / f"expr_{idx}_raw.wav"
        wav_path = audio_dir / f"expr_{idx}.wav"
        samples, sample_rate = kokoro.create(spoken, voice=voice, speed=speed, lang="en-us")
        sf.write(str(raw_wav), samples, sample_rate)

        subprocess.run(
            [
                "ffmpeg", "-y", "-i", str(raw_wav),
                "-af", (
                    "silenceremove=start_periods=1:start_threshold=-45dB:detection=peak,"
                    "areverse,silenceremove=start_periods=1:start_threshold=-45dB:detection=peak,"
                    "areverse,apad=pad_dur=0.05"
                ),
                "-ar", str(SR), "-ac", "1", str(wav_path),
            ],
            check=True,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
        )
        wav_paths.append(wav_path)
    return wav_paths


def read_wav_mono(path: Path) -> np.ndarray:
    with wave.open(str(path), "rb") as wf:
        assert wf.getframerate() == SR and wf.getnchannels() == 1
        return np.frombuffer(wf.readframes(wf.getnframes()), dtype=np.int16).astype(np.float32) / 32768.0


def build_ambient_bed(duration_sec: float, sr: int = SR) -> np.ndarray:
    """Synthesize a warm, non-distracting minimalist ambient harmonic pad."""
    n = int(round(duration_sec * sr))
    t = np.linspace(0, duration_sec, n, endpoint=False, dtype=np.float64)

    chord_palette = [
        [220.00, 261.63, 329.63, 392.00, 493.88],  # Am9
        [174.61, 220.00, 261.63, 329.63, 392.00],  # Fmaj9
        [130.81, 196.00, 246.94, 293.66, 329.63],  # Cmaj9
        [196.00, 246.94, 293.66, 329.63, 440.00],  # G6/9
    ]
    seg_len = duration_sec / len(chord_palette)

    left = np.zeros(n, dtype=np.float64)
    right = np.zeros(n, dtype=np.float64)
    pad = min(1.2, seg_len * 0.25)

    for c_idx, freqs in enumerate(chord_palette):
        start_s = c_idx * seg_len
        end_s = (c_idx + 1) * seg_len
        s_idx = max(0, int((start_s - pad) * sr))
        e_idx = min(n, int((end_s + pad) * sr))
        seg_t = t[s_idx:e_idx]

        env = np.ones_like(seg_t)
        fi_mask = seg_t < (start_s + pad)
        if np.any(fi_mask):
            p = np.clip((seg_t[fi_mask] - (start_s - pad)) / (2.0 * pad), 0.0, 1.0)
            env[fi_mask] *= 0.5 - 0.5 * np.cos(np.pi * p)
        fo_mask = seg_t > (end_s - pad)
        if np.any(fo_mask):
            p = np.clip(((end_s + pad) - seg_t[fo_mask]) / (2.0 * pad), 0.0, 1.0)
            env[fo_mask] *= 0.5 - 0.5 * np.cos(np.pi * p)

        lfo = 0.88 + 0.12 * np.sin(2.0 * np.pi * 0.25 * seg_t)
        sig_l = np.zeros_like(seg_t)
        sig_r = np.zeros_like(seg_t)
        for i, f in enumerate(freqs):
            w = 0.28 if i == 0 else 0.18
            sig_l += w * (np.sin(2.0 * np.pi * (f - 0.18) * seg_t) + 0.12 * np.sin(2.0 * np.pi * (2.0 * f) * seg_t))
            sig_r += w * (np.sin(2.0 * np.pi * (f + 0.18) * seg_t) + 0.12 * np.sin(2.0 * np.pi * (2.0 * f) * seg_t))

        left[s_idx:e_idx] += sig_l * env * lfo
        right[s_idx:e_idx] += sig_r * env * lfo

    fi = min(int(0.4 * sr), n // 4)
    fo = min(int(1.5 * sr), n // 3)
    left[:fi] *= 0.5 - 0.5 * np.cos(np.pi * np.linspace(0, 1, fi))
    right[:fi] *= 0.5 - 0.5 * np.cos(np.pi * np.linspace(0, 1, fi))
    left[-fo:] *= 0.5 + 0.5 * np.cos(np.pi * np.linspace(0, 1, fo))
    right[-fo:] *= 0.5 + 0.5 * np.cos(np.pi * np.linspace(0, 1, fo))

    stereo = np.stack([left, right], axis=1)
    rms = np.sqrt(np.mean(stereo ** 2)) + 1e-12
    stereo *= (10 ** (-29.5 / 20.0)) / rms
    return stereo.astype(np.float32)


def mix_audio(items, wav_paths, duration_sec: float, audio_dir: Path, use_music: bool) -> Path:
    n = int(round(duration_sec * SR))
    voice_track = np.zeros(n, dtype=np.float32)

    for idx, (item, wav_path) in enumerate(zip(items, wav_paths), start=1):
        clip = read_wav_mono(wav_path)
        rms = np.sqrt(np.mean(clip ** 2)) + 1e-9
        clip = clip * (10 ** (-16.0 / 20.0) / rms)
        peak = np.max(np.abs(clip))
        if peak > 0.85:
            clip *= 0.85 / peak

        edge = int(0.01 * SR)
        if len(clip) > 2 * edge:
            clip[:edge] *= np.linspace(0, 1, edge, dtype=np.float32)
            clip[-edge:] *= np.linspace(1, 0, edge, dtype=np.float32)

        win_start = float(item["start"])
        win_end = float(item["end"])
        speak_offset = 0.22 if idx == 1 else 0.28
        speak_at = float(item.get("speak_at", win_start + speak_offset))

        start_sample = int(round(speak_at * SR))
        end_sample = min(n, start_sample + len(clip))
        print(f"  Audio #{idx}: {speak_at:.2f}s -> {end_sample / SR:.2f}s (window {win_start:.1f}-{win_end:.1f}s)")
        voice_track[start_sample:end_sample] += clip[: end_sample - start_sample]

    mix = np.zeros((n, 2), dtype=np.float32)
    if use_music:
        bed = build_ambient_bed(duration_sec, SR)
        mix[:, 0] = voice_track + bed[:, 0]
        mix[:, 1] = voice_track + bed[:, 1]
    else:
        mix[:, 0] = voice_track
        mix[:, 1] = voice_track

    peak = np.max(np.abs(mix))
    if peak > 0.84:
        mix *= 0.84 / peak

    raw_mix = audio_dir / "mix_raw.wav"
    polished = audio_dir / "mix_polished.wav"
    pcm = np.clip(mix * 32767.0, -32768, 32767).astype(np.int16)
    with wave.open(str(raw_mix), "wb") as wf:
        wf.setnchannels(2)
        wf.setsampwidth(2)
        wf.setframerate(SR)
        wf.writeframes(pcm.tobytes())

    subprocess.run(
        [
            "ffmpeg", "-y", "-i", str(raw_mix),
            "-af", "highpass=f=65,alimiter=limit=0.89:attack=5:release=50",
            "-t", f"{duration_sec:.3f}", "-ar", str(SR), "-ac", "2", str(polished),
        ],
        check=True,
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
    )
    return polished


def render_overlays(items, slides_dir: Path) -> list[Path]:
    overlay_paths = []
    with sync_playwright() as p:
        browser = p.chromium.launch()
        page = browser.new_page(viewport={"width": WIDTH, "height": HEIGHT}, device_scale_factor=1)
        for idx, item in enumerate(items, start=1):
            html = (
                HTML_TEMPLATE
                .replace("__ARABIC_HEX__", ARABIC_HEX)
                .replace("__ENGLISH_HEX__", ENGLISH_HEX)
                .replace("__AR_TEXT__", item["ar"])
                .replace("__EN_TEXT__", item["en"])
            )
            page.set_content(html, wait_until="networkidle")
            page.evaluate("() => document.fonts.ready")
            out = slides_dir / f"overlay_{idx}.png"
            page.screenshot(path=str(out), omit_background=True)
            overlay_paths.append(out)
        browser.close()
    return overlay_paths


def smoothstep(x: float) -> float:
    x = max(0.0, min(1.0, x))
    return x * x * (3.0 - 2.0 * x)


def ease_out_cubic(x: float) -> float:
    x = max(0.0, min(1.0, x))
    return 1.0 - (1.0 - x) ** 3


def compute_slide_state(items, slide_idx: int, t: float, total_duration: float) -> tuple[float, float]:
    start_s = float(items[slide_idx]["start"])
    end_s = float(items[slide_idx]["end"])
    last_idx = len(items) - 1

    fade_out_dur = 0.16
    fade_in_dur = 0.22

    vis_start = 0.0 if slide_idx == 0 else start_s
    vis_end = total_duration if slide_idx == last_idx else end_s
    if t < vis_start or t >= vis_end:
        return 0.0, 0.0

    alpha = 1.0
    dy = 0.0

    if slide_idx > 0 and t < (start_s + fade_in_dur):
        e = ease_out_cubic((t - start_s) / fade_in_dur)
        alpha = min(alpha, e)
        dy = 10.0 * (1.0 - e)

    if slide_idx < last_idx and t > (end_s - fade_out_dur):
        e = smoothstep((t - (end_s - fade_out_dur)) / fade_out_dur)
        alpha = min(alpha, 1.0 - e)
        dy = -6.0 * e

    return alpha, dy


def encode_video(items, overlay_paths: list[Path], audio_wav: Path, duration_sec: float, output_mp4: Path):
    total_frames = int(round(FPS * duration_sec))
    y_top, y_bot = 680, 1280
    band_h = y_bot - y_top

    base_frame = np.empty((HEIGHT, WIDTH, 3), dtype=np.uint8)
    base_frame[:, :] = BG_RGB
    base_band_f = np.full((band_h, WIDTH, 3), BG_RGB, dtype=np.float32)

    overlays_band = []
    static_frames = []
    for path in overlay_paths:
        band = Image.open(path).convert("RGBA").crop((0, y_top, WIDTH, y_bot))
        overlays_band.append(band)
        arr = np.asarray(band, dtype=np.float32)
        a = arr[:, :, 3:4] / 255.0
        full = base_frame.copy()
        full[y_top:y_bot, :, :] = np.clip(arr[:, :, :3] * a + base_band_f * (1.0 - a), 0, 255).astype(np.uint8)
        static_frames.append(full.tobytes())

    output_mp4.parent.mkdir(parents=True, exist_ok=True)
    ffmpeg_cmd = [
        "ffmpeg", "-y",
        "-f", "rawvideo", "-vcodec", "rawvideo", "-pix_fmt", "rgb24",
        "-s", f"{WIDTH}x{HEIGHT}", "-r", str(FPS), "-i", "-",
        "-i", str(audio_wav),
        "-map", "0:v:0", "-map", "1:a:0",
        "-vf", "setsar=1:1", "-aspect", "9:16",
        "-c:v", "libx264", "-profile:v", "high", "-level:v", "4.1",
        "-preset", "slow", "-crf", "16", "-pix_fmt", "yuv420p",
        "-color_primaries", "bt709", "-color_trc", "bt709", "-colorspace", "bt709",
        "-c:a", "aac", "-b:a", "192k", "-ar", str(SR), "-ac", "2",
        "-movflags", "+faststart",
        "-t", f"{duration_sec:.3f}",
        str(output_mp4),
    ]

    proc = subprocess.Popen(ffmpeg_cmd, stdin=subprocess.PIPE, stderr=subprocess.PIPE)
    for f in range(total_frames):
        t = f / FPS
        active = []
        for idx in range(len(items)):
            alpha, dy = compute_slide_state(items, idx, t, duration_sec)
            if alpha > 0.001:
                active.append((idx, alpha, dy))

        if len(active) == 1 and active[0][1] >= 0.999 and abs(active[0][2]) < 0.01:
            proc.stdin.write(static_frames[active[0][0]])
            continue

        canvas_f = base_band_f.copy()
        for idx, alpha, dy in active:
            band = overlays_band[idx]
            if abs(dy) >= 0.05:
                band = band.transform(
                    (WIDTH, band_h),
                    Image.Transform.AFFINE,
                    (1, 0, 0, 0, 1, -dy),
                    resample=Image.Resampling.BICUBIC,
                )
            arr = np.asarray(band, dtype=np.float32)
            a = (arr[:, :, 3:4] / 255.0) * alpha
            canvas_f = arr[:, :, :3] * a + canvas_f * (1.0 - a)

        full = base_frame.copy()
        full[y_top:y_bot, :, :] = np.clip(canvas_f, 0, 255).astype(np.uint8)
        proc.stdin.write(full.tobytes())

    proc.stdin.close()
    err = proc.stderr.read().decode("utf-8", errors="replace")
    if proc.wait() != 0:
        print(err, file=sys.stderr)
        raise RuntimeError("FFmpeg encoding failed.")


def main():
    parser = argparse.ArgumentParser(description="Generate a Midnight Teal 9:16 English educational video.")
    parser.add_argument("episode_json", type=Path, help="Path to episode JSON file.")
    parser.add_argument("-o", "--output", type=Path, default=None, help="Output MP4 path.")
    parser.add_argument("--voice", default=None, help="Kokoro voice ID (default: am_michael).")
    parser.add_argument("--speed", type=float, default=None, help="TTS speaking speed (default: 0.94).")
    parser.add_argument("--no-music", action="store_true", help="Export voiceover only without subtle ambient pad.")
    parser.add_argument(
        "--model-dir",
        type=Path,
        default=Path(__file__).resolve().parent / "models",
        help="Directory to cache Kokoro ONNX model files.",
    )
    args = parser.parse_args()

    episode = json.loads(args.episode_json.read_text(encoding="utf-8"))
    items = episode["expressions"]
    duration_sec = float(episode.get("duration", max(float(x["end"]) for x in items)))
    voice = args.voice or episode.get("voice", "am_michael")
    speed = args.speed if args.speed is not None else float(episode.get("speed", 0.94))
    use_music = (not args.no_music) and bool(episode.get("background_music", True))

    output_mp4 = args.output or (args.episode_json.resolve().parent.parent / "output" / f"{args.episode_json.stem}.mp4")

    with tempfile.TemporaryDirectory(prefix="midnight_teal_") as tmp:
        tmp_path = Path(tmp)
        audio_dir = tmp_path / "audio"
        slides_dir = tmp_path / "slides"
        audio_dir.mkdir()
        slides_dir.mkdir()

        print(f"1/3 Synthesizing {len(items)} voiceovers ({voice}, speed={speed})...")
        wav_paths = synthesize_voiceovers(items, audio_dir, args.model_dir, voice, speed)

        print("2/3 Mixing audio and rendering Midnight Teal typography overlays...")
        audio_wav = mix_audio(items, wav_paths, duration_sec, audio_dir, use_music)
        overlay_paths = render_overlays(items, slides_dir)

        print(f"3/3 Encoding {WIDTH}x{HEIGHT} @ {FPS}fps ({duration_sec:.1f}s) -> {output_mp4}")
        encode_video(items, overlay_paths, audio_wav, duration_sec, output_mp4)

    print(f"Done: {output_mp4}")


if __name__ == "__main__":
    main()
