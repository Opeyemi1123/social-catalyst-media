# TikTok videos

Generator: `tools/tiktok.py` (Python + Pillow + numpy + ffmpeg, Poppins fonts).

1. Write the voiceover script as 5 paragraphs: hook, point 1, point 2, point 3, CTA.
2. Generate the voiceover (ElevenLabs, voice Mike Mills `x2Mp3WLNhBEjiIBi4a4f`, model eleven_v4) and download it as `voice.mp3`.
3. Transcribe it with ElevenLabs Scribe and download the word timings as `words.json`.
4. Write a spec like `example-spec.json` (each scene's `say` = its exact paragraph).
5. `python3 tools/tiktok.py spec.json --stills` to check frames, then `python3 tools/tiktok.py spec.json` to render.

Output: 1080x1920, 30 fps, H.264/AAC, loudness -14 LUFS, logo top-left, text inside TikTok's safe zone.
