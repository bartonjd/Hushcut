# Hushcut

A Windows desktop editor for unprotected M4B, M4A, MP3, AAC and OGG recordings and MKV, MP4 and M4V movies. Hushcut finds words and phrases locally, lets you review each occurrence and saves a separate edited copy or timing map.

## Windows x64

[Download Hushcut 1.0 for Windows x64](https://github.com/bartonjd/Hushcut/releases/download/v1.0/Hushcut-v1.0-windows-x64.exe)

1. Copy **Hushcut-v1.0-windows-x64.exe** to a Windows x64 computer. It includes Python, Qt, the speech engine, FFmpeg and ffprobe. There is no installer. The EXE is unsigned.
2. Double-click the EXE. Allow a few seconds for the app to unpack its tools in your Windows temporary folder.
3. Choose **Auto** or **CPU**. The first analysis needs internet access to download the selected speech model if missing. Later runs reuse it. No separate software installation is required for CPU mode.

For GPU acceleration, use a compatible NVIDIA driver with CUDA 12 cuBLAS and cuDNN 9 available on PATH. The EXE also detects GPU libraries installed by the source launcher. Model weights and NVIDIA libraries are separate from the EXE.

## First use

1. Drop files into the window or choose **Folder** for a single directory. Folder import skips existing Hushcut copies and does not descend into subfolders.
2. Review **Profanity filter → Edit list**. The starter list includes strong language and some words with innocent uses. Change it to suit the audience. For custom terms alone, turn off the filter. Type one word or phrase per line, or append a UTF-8 text file with **Import .txt**.
3. For movies, check the **Audio track** for each file. Start with **Small · English**, **Auto**, **Clean copy**, **Mute** and **150 ms** padding per side. Select **Analyze** for new or incomplete files. If Hushcut has a complete transcript for the current model and track, the review opens automatically. Recognition can miss words, invent words or place boundaries early or late.
4. Select a file and a row. **Original** plays the source passage with your optional volume reduction. **Edited** previews the selected row even if unchecked, along with nearby checked edits. The orange regions show the preview. Checkboxes control what gets exported. These short mono previews are for checking timing. The export uses the source channel count. Change **Start** and **End** in seconds or uncheck false positives. Search and use **All** or **None** to change visible rows only.
5. Click **Review** if prompted, resolve the remaining decisions, then click **Export checked** to render a clean copy. The number on that button counts checked edits. Files with no checked edits are skipped for clean copies. For unattended batches, check **Export newly analyzed files** before starting. This applies once, only to files processed by Analyze. Sources and previous exports stay in place. New names end in “ - clean”, “ - clean (2)” and so on.

Use **…** in Output for another destination. **Reset folder** returns to saving beside each source. **Last output** selects the last copy in Explorer. A new export is required after editing settings or matches.

## Continuing a review

- Reopen the same file with the same model and track. Hushcut saves checkbox decisions and adjusted times locally, including when you remove a file from the queue or close the window. A saved review follows each occurrence through searches and word list changes. Turning off a term removes its edits from the active review.
- Use **Refresh matches** to refit new custom words or recheck matches against a completed transcript. Saved timing adjustments stay in place. **Resume analysis** indicates an incomplete transcript. Click **Analyze** to continue.
- In a mixed queue, choose **Current file** to export a ready recording without waiting for others. **All files** analyzes only recordings that need it. After analysis, export covers ready files with new or changed edits or settings. If every eligible file was already exported in this queue, the button explicitly offers to save again.
- For a portable backup, save a map or recipe. Choose **Load map** above the waveform and open the JSON file to restore the checkboxes and edit times. Confirm the queue-wide padding and method, then check **Save as**. A skip action sets the copy method to Cut. For a movie, use a Skip map or switch the copy method to Mute or Beep.
- Use the same recording, audio track, model and set of matching occurrences. Hushcut checks a sample fingerprint and match positions before loading. Beta transcripts still open. Versions before beta 5 did not save recoverable occurrence data for this feature.

## Choosing language settings

Use the **Theme** dropdown under the Hushcut logo to choose Light, Dark or Harbor. Harbor is the original teal theme and the default. Changes apply immediately. Hushcut saves preferences on analysis, export and normal exit.

| Profanity filter | Words selected by default |
|---|---|
| Full list | Mild, moderate and strong groups |
| Balanced | Moderate and strong groups |
| Strong only | Strong group |
| Off | Custom words only |

Start with **Balanced** if you want to keep milder expressions. **Edit list** shows exactly which group each term belongs to. Move an entry by cutting and pasting the line between groups. New terms from previous versions that have no assigned group start in Strong. **Always allow** excludes exact entries at every level. Longer phrases are separate entries. **Review every use** requests a decision for each occurrence of an active term. Custom words remain active at every level and override exclusions. Masking and quieter previews still use the full profanity list.

**Review ambiguous uses** is on by default. Local rules check for cues such as family relationships, animal names or references to the afterlife. Both singular and plural forms of the term for a child born outside marriage always receive a prompt when active. The explanation changes when nearby words suggest a literal use. The rules can miss a literal use or flag a real insult. For any term that needs closer attention, use **Review every use**.

1. Click **Review** next to the search box to isolate flagged rows, or use the footer review count to jump to a file that needs attention.
2. Listen with **Original**, **Selection** or **Edited**. The orange preview shows what would happen if you edited the current uncertain word.
3. Choose **Keep** for this occurrence or **Edit** to apply the chosen method. **Keep** protects that span from neighboring padding. To decide in bulk, **All** edits every visible row and **None** keeps every visible row. The normal checkbox can change a decision later.
4. Automatic export holds any file with unanswered prompts and continues with other files. After review, export the held files. Already exported, unchanged files are skipped while other files still need export.

## Choosing an export

| Save as | Result | When to use it |
|---|---|---|
| Clean copy | Media with the enabled edits applied | Ordinary audiobook and movie players |
| Edit recipe | A single .hushcut.recipe.json file | Save reviewed decisions and playback instructions without rendering media |
| Skip map | Three small files containing the intervals to skip | Skip matching passages with a compatible player |
| Mute map | Three small files containing the intervals to silence | Keep the original timing with a compatible player |

**Fast encoding** is on by default. Windows Media Foundation handles eligible 44.1 or 48 kHz mono and stereo AAC exports. An unavailable Windows encoder falls back to FFmpeg AAC. Other AAC sources, MP3, Opus and some surround formats use faster encoder settings where available. Fast mode can change quality and file size. Uncheck it to use the original encoder settings and two parallel renders. Recognition's Processor setting is separate. NVIDIA documents [NVENC video codecs](https://docs.nvidia.com/video-technologies/video-codec-sdk/13.0/nvenc-application-note/index.html). This app uses the GPU for recognition and copies movie video directly.

**Edit recipe** saves a portable, versioned file. Choose the method and click **Save recipes**. Cut becomes a playback skip. Mute and Beep retain the original duration. Even a file with every match kept can save a recipe. The [recipe format](RECIPE.md) describes how to interpret decisions and final intervals. Use **Load map** to restore a recipe. Standalone recipe playback is planned.

**Timing maps** avoid media rendering entirely. Choose Skip map or Mute map and click **Save maps**. The queue uses the same checked rows, manual adjustments, overlap merging and padding as a clean copy. Times are measured in the original recording, including the chosen movie track's start delay. The Edited button auditions the selected action in the short audio preview. The source stays untouched.

- **Film.edl** gives [Kodi's video player](https://kodi.wiki/view/Edit_decision_list) cut or mute instructions. Use the same base name as the original movie, in the same folder. Select the audio language you analyzed. A player's seek accuracy and EDL support affect playback. Check the first edits on your player.
- **Film.hushcut.srt** displays SKIP or MUTE cues. An ordinary subtitle player only displays this text. It does not apply the edits.
- **Film.hushcut.json** records the original file name, local signature, duration, one-based track number and millisecond action intervals. It also stores all checked and unchecked occurrences and adjusted times. No matching words or transcript are included. With all rows unchecked, the SRT and EDL are empty and the JSON retains your choices.

Existing files are preserved. If any file in a set already exists, all three new names receive the same number. A player looking for Film.edl will continue using the earlier version until you move it aside and give the preferred file the exact matching name. Use Clean copy for audio players without EDL support.

## Movie tracks

The selector starts on the default audio track or, if none is marked, the first track. Check language, codec, channel layout and track title, particularly with commentary and alternate dubs. Changing the track requires analyzing that track. The recognition cache is separate for each track. The table, start/end controls, waveform clock and timing maps use the movie timeline.

For a clean movie, choose Mute or Beep. The selected audio stream is replaced and marked as the default. Video, other audio tracks, subtitles and attachments are copied where supported by the container. **Alternate tracks and subtitles can still contain the flagged language.** Verify the chosen audio in your player. Use Skip map for synchronized movie skips. Cutting just the sound would break lip sync.

AAC, AC-3, E-AC-3, DTS-family and TrueHD inputs use the local FFmpeg decoders. AC-3 and E-AC-3 up to 5.1 retain their codec. Most other surround MKV tracks, including DTS and TrueHD, use FLAC for the edited channel mix. The resulting file can grow. Object-based audio metadata such as Atmos or DTS:X is lost from the edited track. Unsupported streams or failed timing checks can prevent a clean export. In that case a timing map leaves all original bitstreams intact.

## Reviewing matches

The **Review** settings on the right are saved between sessions. They apply to the editable profanity list even when the profanity filter is off or an edit is unchecked. Custom-only terms remain visible and play at normal volume in **Original**.

- **Mask profanity with asterisks** is on by default. It covers Match, Context, result tooltips and source file names. Turn it off to reveal the words without changing the selected row or search. Text you type into search and the editable lists remains readable. The underlying transcript cache contains the original words.
- **Quieter profanity in Original** is off by default. Turn it on to lower detected profanity by 18 dB during Original and Selection playback. This setting has no effect on Edited playback or exports. Speech recognition and word boundaries are imperfect, so some language may still be audible.
- **Fit custom words on analysis** is on by default. When you choose **Analyze** or **Refresh matches**, Hushcut looks for nearby pauses around custom matches and limits padding to those gaps. It also works with cached transcripts. This step skips profanity-list overlaps, raw AAC and edits you already adjusted. Where no clear boundary is available, check the recognition timing manually.
- **Selection** plays just the current row's edit, including its effective padding, even if the row is unchecked. Hover for the time range. **Edited** lets you hear how the remaining words flow together.
- Use **Fit** on a single row after changing the list or to fit a raw AAC excerpt. **Fitted** means at least one edge was adjusted to a pause. **Reset** restores the recognition times and ordinary padding. Manually changing an edge restores ordinary padding on that side. Connected speech, breaths and background sound can confuse gap detection. Check short words by ear.
- Hover over a review row and hold **Alt** to see the first and last letters of each masked word in Match and Context. Words with three letters or fewer show only their first letter. For example, `red apple` appears as `r** a***e` when both words are masked. Each word in a phrase is treated separately.
- While holding **Alt**, add **Ctrl** to read the entire row. Release **Ctrl** to return to partial masking. Release **Alt**, move away or switch windows to restore full masking. **Ctrl** alone leaves the row masked. Footer hints follow the keys you hold, and the selected edit stays in place.
- All matches are **bold**. The underlined words in Context identify the particular occurrence for that row. This is especially useful when a name appears several times together.
- Press **Ctrl+F** to find text in Match and Context. Search ignores case and highlights every occurrence in yellow. Searching for the actual word also highlights it behind asterisks. **Esc** in the search box clears the filter. The shown count refers to visible rows. The selected count includes checked rows hidden by the search.

## Choosing settings

| Option | Effect |
| --- | --- |
| Mute | Silence across all channels. Keeps the timeline, useful for audiobooks. |
| Beep | Replaces each region with an 880 Hz tone. Keeps the timeline. |
| Cut | Removes the selected intervals. Shortens playback and adjusts chapter times for M4B, M4A and MP3. |
| Padding | Extends both ends of each match. Raise it for clipped consonants, lower it if neighboring dialogue disappears. Overlapping edits merge. |
| Small · English | Recommended starting point for English speech. |
| Tiny · English | Smaller model for quick passes. Spot-check for omissions. |
| Turbo · multilingual | Optional larger download for multilingual audio or a second pass. Language is detected per block. Supply your own words in the spoken language. |
| Processor | Auto tries the NVIDIA GPU first and can fall back to CPU. GPU requires CUDA. CPU uses INT8. Changing processor alone reuses cached recognition. |

Matching is case-insensitive and uses whole tokens. “ass” does not match “class”. Hyphens separate tokens. Straight and curly apostrophes are equivalent. Add inflections, contractions and likely alternate spellings explicitly. Phrases can cross a transcription checkpoint, with a maximum gap of one second between words. The longest phrase at a given start wins. Exact token matching works best for languages that separate words with spaces.

**Review limits.** Listen to a representative section before processing a series. Music, overlapping speakers, names, low volume, accents and rapid speech can reduce recall. Only recognized words can be flagged. Review a missed word by trying another model or adding the spelling you heard the model use. The checked regions silence, replace or cut everything in those time spans, including music. Changing the list rematches transcripts automatically. Word lists and output preferences persist. Manual adjustments and checkbox decisions are stored separately for each audio track and model.

## Installation and maintenance

**Running from source.** Keep the application files together and double-click **Start Hushcut.cmd**. This launcher accepts audio file paths and needs 64-bit Python 3.12 or 3.13 available as `python`, plus `ffmpeg` and `ffprobe` on PATH. On first launch the script creates an isolated Python environment, installs the core packages and attempts the GPU packages when nvidia-smi is available. Allow several GB for packages, models and download caches.

The program does not upload recordings. An internet connection is needed to install missing packages and download new recognition models. Subsequent analysis can use local models. The optional models use the Hugging Face cache.

- `%USERPROFILE%\.cache\hushcut\settings.json` stores the word lists and preferences.
- `%USERPROFILE%\.cache\hushcut\transcripts` contains readable, unredacted word timings and local review decisions. Save a JSON backup before deleting that folder. Deleting it while the app is closed clears all reviews and forces reanalysis. Keep it to resume interrupted jobs. Short audition WAVs use a temporary directory removed on normal close.
- A previously installed model in `%USERPROFILE%\.cache\hushcut\models\small.en` takes priority over the Hugging Face cache. The source launcher keeps its Python environment in `venv` under the same Hushcut cache root. The latest launch log is `last-run.log`.
- Cancellation takes effect between recognition operations or export blocks. An active model download or initialization may have to finish first. Source changes detected before export require another analysis.

## Building and testing

In PowerShell at the project root, use a clean Windows x64 Python environment with FFmpeg and ffprobe on PATH.

```powershell
py -3.12 -m venv .build-env
.\.build-env\Scripts\python.exe -m pip install -r requirements-build.txt
.\.build-env\Scripts\python.exe -B -m unittest -v
.\.build-env\Scripts\python.exe -B build_windows.py
Start-Process .\dist\Hushcut-v1.0-windows-x64.exe -ArgumentList '--self-test' -Wait
Get-Content .\hushcut-self-test.log
```

The builder downloads the [Gyan 9.1 essentials archive](https://github.com/GyanD/codexffmpeg/releases/tag/9.1), verifies its pinned SHA-256 and embeds the two unmodified FFmpeg tools. For offline builds set `HUSHCUT_FFMPEG_ZIP` to the downloaded archive. The release includes the build configuration, license and source link in THIRD-PARTY-NOTICES.txt, plus the corresponding FFmpeg source archive.

The self-test checks the interface, bundled tools, speech libraries, voice detector, word fitting and a synthetic audio edit. To check transcription too, pass the path of a short speech recording and `CPU`, `GPU` or `Auto` after `--self-test`. The test uses a temporary transcript cache and ends the log with `PASS` on success.

## Engineering notes

Hushcut processes the queue in four stages.

1. **Probe and identify.** FFprobe reads the stream layout, chapter list, attached picture and approximate duration. A cache key combines canonical path, file size, modification time, samples from three file positions, model and pipeline revision. It is a quick change detector. If an external edit preserves all of these values, clear the cache. The displayed duration updates from decoded samples after analysis.
2. **Transcribe locally.** FFmpeg streams 16 kHz mono PCM. One [faster-whisper](https://github.com/SYSTRAN/faster-whisper) model stays loaded for successive jobs. CTranslate2 runs FP16 on CUDA or INT8 on CPU. Voice detection splits speech into windows up to 15 seconds, processed in batches of 12 on GPU or 4 on CPU with beam size 1. Four-minute checkpoints have two seconds of context on either side. Midpoint ownership reduces duplicates, but words near boundaries still need review. The JSON cache is independent of word lists. PCM use is bounded. Transcript and index memory scale with all queued words.
3. **Match and review.** The matcher uses normalized tokens and a prefix tree of phrases. Adjustments produce a list of intervals in original source time. Preview decodes only the surrounding passage where seeking is available. Raw ADTS AAC may require decoding from the start to reach an exact offset.
4. **Render.** Auto export overlaps recognition with up to four independent file renders, depending on processor count and speed settings. Each render decodes the selected audio in four-second floating-point blocks and applies short boundary fades. Movie output uses [FFmpeg stream copy](https://ffmpeg.org/ffmpeg.html#Streamcopy) for the video and untouched streams. The temporary output is checked before publication. Normal audio files use their first audio stream.

M4A and M4B use AAC or preserve ALAC encoding. MP3 uses LAME. Raw AAC uses ADTS. OGG uses Vorbis or Opus for Opus input. Lossy audio is re-encoded and can acquire small amounts of codec padding. Metadata copying is best effort. A test M4B retained cover art, book title and chapter titles. Cut retimes surviving chapters and can omit fully removed chapters. Protected media is unsupported.

## Example benchmarks

On the RTX 5080 Laptop GPU and Core Ultra 9 275HX, a 385.5-second MP3 of repeated synthesized English speech yielded 72 of 72 expected matches across three terms. With Small English already loaded, recognition including probing and checkpoint writes took 2.51 seconds on GPU and 27.5 seconds on CPU. A GPU-run cache lookup took 0.056 seconds. These measurements exclude rendering and initial model loading. They are a repeatable workload, not an audiobook accuracy guarantee.

An additional GPU queue test detected three matches and checked decoded silence in each of the five formats. The automated engine tests exercise all three render modes, cover art, chapter timing, source preservation, name collisions, phrase handling, cancellation and checkpoint resume. From PowerShell in this directory run `& "$env:USERPROFILE\.cache\hushcut\venv\Scripts\python.exe" -B -m unittest -v`.

### Export speed

The local 385.5-second speech test used the same 25 half-second mute intervals per file. The stereo 44.1 kHz M4B took 8.97 seconds with standard settings and 1.37–1.46 seconds with fast encoding. The faster M4B was 7.78 MB versus 5.49 MB. The mono 22.05 kHz MP3 took 0.66 seconds with standard settings and 0.47 seconds with fast encoding. These are export times only. The codec, number of channels, CPU load and storage affect results.

Generated movie checks included two languages, delayed audio and 5.1 sound. The tests compared the compressed video, untouched audio and subtitle payloads and checked chapter titles, mute positions, timing and default-track selection. They also checked that changing tracks changes the recognition input and cache. Actual player behavior and commercial disc mixes can differ.
