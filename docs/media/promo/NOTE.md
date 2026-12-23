# Promo: how it was made and checked

`promo.mp4` (1920x1080) and `promo-square.mp4` (1080x1080) are one 89-second film in two layouts,
rendered from `film/index.html`. `poster.png` is the wide cut's cold-open frame at 3.2 s.
Voice, music and sound effects are from ElevenLabs (`../voice.py`, `../music.py`); the words are in
`script.md` and the post in `reddit.md`.

## Gates

| Check | Wide | Square |
|---|---|---|
| G0 length and audio | 89.00 s, audio present | 89.00 s, audio present |
| G2 no empty frame | pass | pass |
| G3 end card | pass (final shot 2.6 s, 3 %) | pass (final shot 2.6 s, 3 %) |
| G5 no page chrome | pass | pass |
| Video / audio | h264, aac 48 kHz | h264, aac 48 kHz |
| Loudness | -14.1 LUFS, true peak -1.2 dBFS | -14.1 LUFS, true peak -1.2 dBFS |
| Voice lines heard (faster-whisper) | 7 of 7, in order | 7 of 7, in order |
| Privacy scan (OCR, every frame) | 2670 frames, 0 hits | 2670 frames, 0 hits |

The G3 end-hold reading (0.03 s, "mid-motion") is intended: the end card's text holds for the whole
2.6 s while the skull's eyes and sparks keep moving. The privacy scan skips the end card's approved
github.com links and the staged demo app's docstring date and one made-up git hash. Nixi's scenes were
recorded at 3x and are never shown above their own pixels.

## The sheet, frame by frame

1. Cold open: the skull with a thermometer and a fan, "Nixi. A desktop companion for NixOS."
2. Twelve faces: the antenna face, "Pick one, or add your own with a plugin."
3. Twelve faces: the skull with an alarm clock.
4. Talk to him: the skull listening, "Hey Nixi" or a key, speech-to-text on your machine.
5. Part of your desktop: Settings open on the Look tab, the eye colour picker.
6. Full control: a staged desktop with code and terminals, the headline typing in.
7. Full control, when you allow it: the desktop tinted while nixi's agent drives it through ai-mirror, the skull over a terminal.
8. Full control: the same tinted desktop a beat later, the skull's eyes turned.
9. Your desktop stays yours: the skull alone, Super+Shift+Esc takes control back.
10. Watches your agents: a "run the tests" card beside the thinking skull.
11. Watches your agents: an approval card, "Can I run this?", with yes and no.
12. Your day, in one place: a WhatsApp card beside the skull.
13. Knows when to be quiet: the skull in its meeting tie, a held agent summary shown as text above it.
14. Looks only when you ask: the skull alone, the caption on blocking the look.
15. Plugins: a News card beside the skull.
16. End card: the skull, "Nixi", and the two repo links.
