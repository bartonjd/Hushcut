## Hushcut v1.0.0b2 for Windows x64

Download **Hushcut-v1.0.0b2-windows-x64.exe** and double-click it. You only need the EXE. It includes FFmpeg, ffprobe, Python and the desktop interface. The first analysis downloads the selected speech model if needed. CPU processing requires no separate installation. GPU recognition uses compatible NVIDIA libraries when available.

- **Fit custom words on analysis** uses short pauses to protect neighboring syllables from the edit and its padding. Run **Analyze queue** to apply it to an existing transcript. Automatic fitting excludes profanity overlaps and raw AAC.
- **Selection** plays just the proposed edit, including padding. **Fit** adjusts a single match. **Reset** restores the recognition times.
- Movie exports preserve the selected audio track's start delay with the bundled FFmpeg version.

Finish any pending edits before switching versions. Your existing settings, models and cached transcripts are reused on the same Windows account.

**Beta limitations**

The EXE is unsigned. Recognition and pause detection can misplace edits, particularly with continuous speech. Listen to a sample before sharing an export. Alternate movie audio and subtitles may contain the original language. See the [user guide](https://github.com/bartonjd/Hushcut/blob/v1.0.0b2/README.md) for setup, cache privacy and format details.

The separate FFmpeg source archive, third-party notices and checksums are for reference.
