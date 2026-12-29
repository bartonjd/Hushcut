# Hushcut edit recipe v1

**Save as → Edit recipe** writes one UTF-8 JSON file per reviewed source with matches. The file name ends in `.hushcut.recipe.json`. Existing files are preserved. This export does not modify the original media or require a render.

## Playback

Check `format` for `hushcut.recipe`, `version` for `1` and `timebase` for `original_media_ms`. Use the original unedited media. Select the one-based `source.audio_track` and verify the source before applying edits. A different edition, track, intro or playback timeline can shift spoken words.

Read `intervals` in order. These are the final instructions after padding, overlap merging and protection of explicitly kept spans. Each start is inclusive and each end exclusive. Times are integer milliseconds from the beginning of the original media, including the track start delay. Do not apply that delay or padding again. Do not shift later times after a skip.

| Action | Playback behavior |
|---|---|
| `skip` | Seek to the end of this interval, including video if present. |
| `mute` | Silence the selected audio until the interval ends. |
| `beep` | Replace audio with a tone at `tone_hz` until the interval ends. |

An empty array means the recording needs no playback edits. A player should reject malformed or out-of-range intervals and unsupported versions or actions.

## Review data

The top-level `action` and `padding_ms` describe the chosen defaults. Each item in `edits` describes a single match. It includes the word's adjusted start and end, its padded start and end, a category (mild, moderate, strong or custom), whether it is enabled and whether the user explicitly chose a decision. Use `intervals` for playback. Individual edits can overlap, and some are intentionally disabled. Review prompts must be resolved before saving.

### Restoring a review

The top-level `model` identifies the speech model. Each `occurrence` contains the first and last zero-based token positions (inclusive), followed by the original track start and end in milliseconds. `track_ms` stores the adjusted times on the same audio track clock. `limits_ms` stores optional fitted padding limits in that clock. An absent limit is JSON null. Use `enabled` for the checkbox and `reviewed` to tell whether a decision was made explicitly. Loading a map confirms all of its choices, including unchecked rows.

**Load map** accepts both recipes and `hushcut.map` JSON files saved with beta 5 or later. The latter store the sample fingerprint and audio track at the top level and include the source filename. The media, model, track and occurrence set must agree. Older playback intervals alone cannot reconstruct individual choices. Empty playback intervals are valid when all occurrences were kept.

The source object records size in bytes, original duration in milliseconds, the track number, audio offset in milliseconds and a portable sample fingerprint. Compute SHA-256 over the decimal byte count in ASCII followed by up to 65,536 bytes read at each offset 0, floor(size / 2) and max(0, size − 65,536), in that order. This is a quick change detector. Unsampled edits can go undetected.

The JSON omits original file paths, filenames, words, transcript text and word lists. The recipe filename uses the source stem. Timing, categories and the sample fingerprint may identify a recording. A recipe contains no media and cannot play by itself.
