# Midnight Teal Video Template — Abanoub Wagdy's Zone

Reusable generator for 30-second vertical (`9:16`, `1080×1920`, `30 FPS`, H.264 MP4) educational English expression videos using the official **Midnight Teal** visual identity:

- Background: `#17191D`
- Arabic translation (above, centered): `#FFFFFF` (`Cairo Bold`)
- English expression (below, centered): `#19D3C5` (`Montserrat ExtraBold`)
- Audio: Local neural English pronunciation (`Kokoro v1.0`) + optional subtle ambient bed

## Setup

```bash
pip install -r video-template/requirements.txt
playwright install chromium
```

*(Requires `ffmpeg` on `PATH`. On first run, `generate_video.py` automatically downloads Kokoro v1.0 weights into `video-template/models/`.)*

## Generate an Episode

```bash
python3 video-template/generate_video.py \
  video-template/episodes/episode-01.json \
  -o video-template/output/episode-01.mp4
```

### Useful Options

- `--no-music` — Voiceover only (no background ambient pad)
- `--voice am_michael` — Choose any Kokoro voice (e.g., `am_michael`, `am_adam`, `af_heart`, `bf_emma`)
- `--speed 0.94` — Adjust speaking pace

## Creating New Episodes

Copy `video-template/episodes/episode-01.json` to `episode-02.json` and update each entry's `start`, `end`, `ar`, `en`, and optional `spoken` text, then re-run `generate_video.py`.
