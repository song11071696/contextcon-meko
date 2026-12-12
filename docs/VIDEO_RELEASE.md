# Demo video: release record

Published publicly on 2026-12-12 with owner approval: https://youtu.be/cR2ZaxXY7ug (player shows 2:53). The SHA-256 below is of the local master file that was uploaded; YouTube re-encodes, so it cannot verify the player version.

| Field | Value |
|---|---|
| File | `dist/NeverTwice-demo.mp4` (rendered by `scripts/render_video.py`; `dist/` is not committed) |
| SHA-256 (local master file) | `2e6201ffb2e574ec064141a52b67276608f4ea2f3b4373af97540f57f101afe4` |
| Size | 2,076,766 bytes |
| Duration | 173.0 s (164 s of caption segments + last frame held); H.264 1280×720, silent AAC track |
| Content | Captions only, no voice, no music; screenshots of `web/` (replay of frozen run 20261212-133235) and the slides. Script: `docs/DEMO_VIDEO_SCRIPT.md` |
| Rendered from | commit `65f686bebd0349184496a436ffe039e7a715e638` (captions and slides unchanged since; the slide-10 caption says "43 unit tests", the count at that commit; current count 56 Python unit tests plus a node check of the Live ask badge) |

## What the SHA-256 does and does not prove

The SHA-256 above is of the **local master file** `dist/NeverTwice-demo.mp4`, the file that will be uploaded. It identifies that uploaded **source file** only.

- YouTube re-encodes every upload, so the streams a viewer plays (or any copy downloaded from the player) are different files and **will not** match this hash. The hash cannot verify the player version.
- The original uploaded file can be downloaded only by the channel owner from YouTube Studio; there is no public way to fetch it, so a third party cannot check the hash against what YouTube holds.
- What a reviewer can check: the master file from this record (or a copy the owner provides) against the hash, and the published video's content and duration (~173 s) against `docs/DEMO_VIDEO_SCRIPT.md`.
