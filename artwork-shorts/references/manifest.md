# Project contract

## Contents

1. Project, rights, evidence
2. Research and story
3. Review gates
4. Compiled timeline and script interfaces

## Project, rights, evidence

Use UTF-8 JSON, `schema_version: 1`. All project file paths are relative to the
directory containing `project.json`; never put work products inside the installed
skill. Normalized coordinates use the EXIF-transposed source image, origin top left.

Top-level fields:

- `project_id`, `language` (`ko` default), `benchmark` (URL, inspection status, notes).
- `output`: `width:1080`, `height:1920`, `fps:30`, `font_path` (absolute or project-relative TTF/OTF/TTC), `font_size:60`, `background:"#101014"`, `caption_box:[72,1100,900,1540]` in output pixels, `max_upscale:2.0`.
- `artwork`: `title`, `artist`, `date_display`, `source_url`, `image:{path,sha256,width,height}`, `rights`.
- `music`: `title`, `creator`, `source_url`, `path`, `sha256`, `rights`, `start_seconds:0`, `volume_db:0`, `target_lufs:-18`, `fade_in:0.5`, `fade_out:1.5`, `loop:false`.
- `research`, `story`, `reviews`, `publish:{title,description,tags}`.

Each `rights` object contains:

```json
{"status":"pending","basis":"","license_url":"","commercial_use":false,
 "derivatives":false,"territory_review":"pending","attribution_required":false,
 "attribution":"","evidence":[]}
```

Approved status is `verified`; territory review is `verified` with a written
`territory_note` explaining the source/jurisdiction check. Evidence entries are
`{path, sha256, url, retrieved_at}`. Retain an exact local official license/API/page
snapshot or a screenshot plus a provenance note; do not manufacture evidence or
relabel uncertain material. Downloads alone never approve rights.

Allowed default bases: `CC0`, `Public-Domain`, `CC-BY-4.0`,
`YouTube-Audio-Library`, `Explicit-License`. CC-BY-SA, NC, ND and ambiguous
licensing are excluded from this conservative workflow; select another asset.
Art additionally requires `work_rights:"verified"` and
`reproduction_rights:"verified"` after separately checking the underlying work and
the exact reproduction. `import-art` initializes these fields as pending. Music additionally
requires `composition_rights:"verified"`, `recording_rights:"verified"`,
`sync_allowed:true`, `content_id_status` (`no_known_claim`, `claim_cleared`,
`unknown`, `active_claim`) and `content_id_note`. Unknown is not proof of no claim;
it emits a warning and requires Studio checks if upload is later authorized.

## Research and story

`research.sources`: `[{id,url,title,kind,accessed_at,snapshot_path}]`.
`kind` is `museum`, `catalogue`, `scholarship`, or `other`.

`research.claims`: `[{id,kind,text,source_ids,qualification,confidence}]`.
`kind` is `fact`, `source_interpretation`, `visual_observation`, or
`creative_question`. Facts and sourced interpretations require valid sources;
observations must be visibly defensible; questions must not smuggle in false
premises. Do not invent relationships, thoughts, emotions, gaze targets, or events.

`research.points`: 3–5 objects with `id`, `label`, `bbox:[x0,y0,x1,y1]` in [0,1],
`visual_note`, `claim_ids`, optional `look_to:[x,y]`. These are semantic points
chosen after viewing the image. Face detectors are optional hints, never truth.

`story`: `hook`, `thesis`, `original_commentary:true`, `reasoning`,
`cuts` (one per distinct point, 3–5), and `ending`.

Each cut: `{point_id,duration,crop_scale,caption,claim_ids,transition,
transition_seconds}`. `crop_scale` is a single fixed scale for the fitted point
viewport, not the entire image; use `1.0` by default (allowed 0.7–2.0). It never
changes over time. `transition` is `cut` or `dissolve`, defaulting to `cut`;
`transition_seconds` is 0 for cut, 0.15–0.6 for dissolve. The transition is **inside
the beginning of the incoming cut**, so total duration is the sum of cut lengths
plus ending. A dissolve only blends two fixed views. Use hard cuts unless the
user requests a dissolve. Omitted transition duration defaults to zero.

Ending: `{duration:6,caption,claim_ids}`. Cut directly to the entire artwork with
proportional letterboxing and hold that same view for the whole ending duration.
There is no zoom, pan, or animated pullout. Never crop the full image at the ending, distort its
aspect ratio, outpaint, animate faces, or generate new artwork. Default target
length is 30–45 seconds; 3–5 points plus 5–8 seconds for the reveal. Custom
durations up to 180 seconds are supported subject to current Shorts rules.

Legacy projects remain readable: a cut with `zoom_start` uses that value as its
fixed `crop_scale`; `zoom_end` never animates. Legacy `ending.hold_seconds` is
ignored because the entire ending is held still. The plan and preflight record
migration warnings. To migrate, replace both zoom fields with `crop_scale` and
remove `ending.hold_seconds`; do not mix old and new scale fields. Re-run `plan`
and actually review the resulting storyboard before recording a fresh hash.

Each `caption` is plain UTF-8 text, at most two manually chosen lines. Each claim
used by a cut must appear in its `claim_ids`; even a visually based sentence has
a `visual_observation` claim. Rephrase source descriptions; do not copy a video
script or lengthy museum text. Text renderer wraps within the caption box and
fails if it cannot fit without dropping below the legible minimum. Captions are
burned into video pixels with white fill, black outline, and a soft dark shadow,
without an opaque background panel. SRT remains a separate, plain-text sidecar.

## Review gates

`reviews.policy`: `{status,reviewer,checked_at,image_sha256,full_image_reviewed,
risks,notes,official_urls}`. Risk keys: `nudity`, `sexualization`,
`sexualized_minors`, `graphic_violence`, `non_graphic_violence`, `disturbing`,
`hate_symbols`, `self_harm`. Values: `unknown`, `none`, `present`. Default mode
excludes any present risk; ambiguous works remain pending. Use `pass` only after
real visual review. This conservative filter is stricter than YouTube's minimum
rules. It is not an automatic content classifier or a legal approval.

`reviews.editorial`: `{status,claims_verified,visual_points_verified,
original_analysis,notes}`; require `pass` and all true for planning.

`reviews.storyboard`: `{status,plan_sha256,crops_reviewed,subtitles_reviewed,
thumbnail_reviewed,notes}`; require `pass`, exact compiled plan hash and all true
for rendering. Review a contact sheet and all source regions including the
ending. Use the actual plan hash printed by `pipeline.py plan`.

`reviews.final`: `{status,video_sha256,watched_full,audio_checked,notes}`. Requires
the final file's exact hash and actual playback review for release packaging.
The technical QA report alone cannot set these values.

## Compiled timeline and script interfaces

`pipeline.py` owns validation and geometry. Public functions:

```python
validate_project(project: dict, root: pathlib.Path,
                 require_storyboard: bool = False) -> dict
# returns {ok: bool, errors: list[str], warnings: list[str]}
compile_timeline(project: dict, root: pathlib.Path) -> dict
```

Compiled timeline excerpt (the middle detail segments are omitted here):

```json
{"schema_version":1,"plan_sha256":"...","width":1080,"height":1920,
 "fps":30,"total_frames":1050,"duration":35.0,"source_width":4000,
 "source_height":3000,"camera_motion":"none","warnings":[],"segments":[
  {"id":"p1","kind":"detail","start_frame":0,"frames":150,
   "start":0.0,"duration":5.0,"start_rect":[0.1,0.1,0.3,0.574074],
   "end_rect":[0.1,0.1,0.3,0.574074],"camera_motion":"none",
   "crop_scale":1.0,"caption":"...",
   "claim_ids":["c1"],"transition":"cut","transition_frames":0,
   "hold_frames":150},
  {"id":"ending","kind":"full","start_frame":810,"frames":240,
   "start":27.0,"duration":8.0,"start_rect":[0.0,-0.685185,1.0,1.685185],
   "end_rect":[0.0,-0.685185,1.0,1.685185],"camera_motion":"none","caption":"...",
   "claim_ids":["c1"],"transition":"cut","transition_frames":0,
   "hold_frames":240}
 ]}
```

Rects are `[x0,y0,x1,y1]` normalized to the source image. The *pixel* rect aspect
ratio equals 9/16. Detail rects stay inside source bounds when feasible. Full
rects deliberately extend outside bounds for black letterbox padding. `start`
and `duration` are frame-quantized. `start_rect` and `end_rect` must be identical;
the renderer rejects old moving timelines. The final full-art view is held for
all ending frames. `plan_sha256` covers all content, media hashes,
style and research relevant to render but excludes reviews and output paths.
Each segment also contains `start_crop_px`, `end_crop_px`, `start_upscale` and
`end_upscale`; detail segments retain the single `crop_scale`. Pixel rectangles
use floating-point source coordinates and may extend beyond the image for padding.

`render.py --project PROJECT_JSON --out OUTPUT_DIRECTORY [--preview] [--force]`
must call `validate_project(...,require_storyboard=True)`, refuse errors, and
compile the timeline itself. Preview uses 360×640 and the original timeline;
full uses 1080×1920. Write `preview.mp4` or `final.mp4`, `captions.srt`, and
`render.json` with video SHA-256, dimensions, duration, caption style, camera
motion status, thumbnail metadata, and FFmpeg command notes. Final rendering
also writes `thumbnail.jpg` (1080×1920 JPEG) from the actual first composed frame,
including its caption. Preview writes `preview-thumbnail.jpg` (360×640) instead.
`render.json.thumbnail` records `filename`, `path`, `sha256`, `width`, `height`,
`frame:0`, and `segment`. QA resolves `thumbnail.jpg` next to the final video,
checks its dimensions and hash, and packaging requires that same verified file.
Never substitute a stale plan thumbnail for a missing final-output thumbnail.
Stream frames from Pillow to FFmpeg (H.264 yuv420p, AAC 48kHz, faststart); do not
dump thousands of frame files. Cache each static shot and subtitle layer, use measured text
layout, preserve all glyphs, and fail visibly on missing fonts. Normalize and
fade the licensed BGM; do not silently loop without `music.loop:true`.

`acquire.py` independently handles `search-art`, `fetch-art`, `download-media`,
and `capture-evidence`; do not import rendering modules. Use bounded downloads,
timeouts/retries, hash/checksums, exact metadata snapshots, and small stdout JSON
summaries. It never sets editorial/policy approvals or writes review flags.
