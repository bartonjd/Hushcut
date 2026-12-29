## Hushcut 1.0 for Windows x64

Download **Hushcut-v1.0-windows-x64.exe** and double-click it. You only need the EXE. It includes FFmpeg, ffprobe, Python and the desktop interface. The first analysis downloads the selected speech model if needed. CPU processing requires no separate installation. GPU recognition uses compatible NVIDIA libraries when available.

- **Edited** always previews the selected match, including unchecked rows and occurrences marked Keep. Nearby checked edits still play. Previewing leaves checkboxes, exported audio and recipes unchanged.
- The **Theme** picker under the logo offers Light, Dark and Harbor. Harbor keeps the original teal look.
- Drop a previously analyzed file to resume the review automatically. New files use **Analyze**. Choose **Current file** to work on one item in a mixed queue.
- Checkbox decisions and timing changes save locally. **Load map** restores a JSON map or recipe from beta 5 or later when the recording, track, model and matches agree.
- Only checked edits affect rendered media and playback intervals. All-unchecked maps preserve the review and contain no playback cues.
- Choose **Full list**, **Balanced** or **Strong only**. Edit the three language groups and add exceptions with **Edit list**. Switch off the profanity filter to use just your custom words.
- **Review ambiguous uses** flags potential literal meanings for a Keep or Edit decision. The batch waits to export affected files and continues processing other files.
- **Save as → Edit recipe** writes a versioned JSON file containing decisions and resolved playback intervals without transcript text. Recipe playback is planned for a later version.

Finish any pending edits in versions older than beta 5 before switching. They did not save enough information to restore checkbox decisions. Your existing settings, models and cached transcripts are reused on the same Windows account.

**Known limitations**

The EXE is unsigned. Context rules use nearby words and can miss ambiguous uses. Recognition and pause detection can misplace edits. Listen to a sample before sharing an export. Alternate movie audio and subtitles may contain the original language.

The separate FFmpeg source archive, third-party notices and checksums are for reference.
