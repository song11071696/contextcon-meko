"""Caption-only demo video (no voice, no music) from real screenshots of the replay UI and the slides.
Segments are defined in SEGMENTS; also written to docs/DEMO_VIDEO_SCRIPT.md."""
import os, subprocess, textwrap
from PIL import Image, ImageDraw, ImageFont
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SH, FR, OUT = os.path.join(ROOT, "media", "shots"), os.path.join(ROOT, "media", "video", "frames"), os.path.join(ROOT, "media", "video")
W, H = 1280, 720
F = lambda s, b=False: ImageFont.truetype(f"/usr/share/fonts/truetype/dejavu/DejaVuSans{'-Bold' if b else ''}.ttf", s)
SEGMENTS = [
 ("slide-01.png", "NeverTwice: support agents that never solve the same problem twice. Built on one Meko datapack. All data is synthetic.", 7),
 ("slide-02.png", "Support queues are mostly repeats, yet every bot, channel and engineer re-investigates them from scratch.", 7),
 ("slide-03.png", "Two triage bots, a Tier-2 solver and a curator share ONE Meko datapack: memory, knowledge, conversations, artifacts.", 9),
 ("slide-04.png", "Each Meko surface has a job: context_search, knowledge base, memory, memory_promote, traces, artifacts, self-learning.", 9),
 ("01-overview.png", "Static replay of a REAL recorded run: 32 synthetic tickets, 309 real Meko calls, 0 real LLM calls (extraction mode). Engineer and customer are simulated oracles.", 9),
 ("02-first-vs-repeat.png", "Measured, first vs repeat: wall time minus hand-off polling sleeps 9.28 s -> 4.48 s (-52%). End-to-end 12.2 s -> 5.1 s, inside Meko calls 9.3 s -> 4.5 s. Reuse hits 15 of 19 repeats.", 12),
 ("02b-graded-modelled.png", "Keyword rubric at first contact: 13 of 15 replies NOT written by the simulated engineer were right. The other 17 are the engineer oracle's own note and pass by construction.", 11),
 ("03-baselines.png", "Modelled, not executed: estimated prompts 97% smaller than a naive all-docs agent; 7 fewer human hand-offs than modelled stateless RAG.", 9),
 ("04-trace-top.png", "Judge trace: 'blank labels on 300 dpi Zebra printers' is NOT in the docs. Ticket T-102 arrives by email.", 8),
 ("05-trace-solver.png", "The KB is too weak, so the (simulated) engineer solves it ONCE. Saved: memory + artifact + decision trace. Tier-1's hand-off is read last, into the reasoning trace only.", 10),
 ("06-trace-curator.png", "End of day 1: the curator promotes verified learnings from agent memory to shared team knowledge (memory_promote).", 9),
 ("07-trace-reuse.png", "Day 2, a DIFFERENT agent (live chat bot) gets T-201. knowledgebase_search returns the promoted fix (rerank 0.997).", 9),
 ("08-replies.png", "It fetches the full write-up as an artifact and replies in 3.7 s and 5 steps (all Meko calls). No Tier-2, no human. The reply passes the rubric.", 9),
 ("09-tickets.png", "Every ticket, its route, wall and Meko time, and whether the first and final reply pass the rubric. Click any ticket for each Meko call.", 9),
 ("10-reopened.png", "A docs answer was wrong (EU webhook IPs). The simulated customer re-opened it; the learning was corrected in place with memory_update.", 10),
 ("11-curation.png", "selflearning_verify is only a single-retrieval replay: its top hit was the ticket's own conversation. Not used as proof of learning.", 9),
 ("12-curation-2.png", "Held-out paraphrases of known issues, fresh conversations: 3 of 6 reused shared learnings, 4 of 6 replies pass, 2 of 6 queued for a human.", 9),
 ("slide-10.png", "43 unit tests + 13 live Meko checks + held-out probe. Ground truth isolated; key stays server-side. github.com/song11071696/contextcon-meko", 9),
]
def frame(img, caption, idx):
    base = Image.new("RGB", (W, H), (14, 17, 22))
    im = Image.open(os.path.join(SH if not img.startswith("slide") else FR, img)).convert("RGB")
    im.thumbnail((W, H - 120 if not img.startswith("slide") else H))
    base.paste(im, ((W - im.width) // 2, 0 if not img.startswith("slide") else (H - im.height) // 2))
    d = ImageDraw.Draw(base, "RGBA")
    lines = textwrap.wrap(caption, 68)
    bh = 26 + 36 * len(lines)
    d.rectangle([0, H - bh - 10, W, H], fill=(0, 0, 0, 215))
    for i, l in enumerate(lines):
        d.text((40, H - bh + 4 + i * 36), l, font=F(28, True), fill=(255, 255, 255))
    p = os.path.join(FR, f"seg{idx:02d}.png"); base.save(p); return p
os.makedirs(FR, exist_ok=True)
lst = []
for i, (img, cap, sec) in enumerate(SEGMENTS):
    lst.append((frame(img, cap, i), sec))
with open(os.path.join(FR, "list.txt"), "w") as f:
    for p, s in lst:
        f.write(f"file '{p}'\nduration {s}\n")
    f.write(f"file '{lst[-1][0]}'\n")
out = os.path.join(OUT, "NeverTwice-demo.mp4")
subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-f", "concat", "-safe", "0", "-i", os.path.join(FR, "list.txt"),
                "-f", "lavfi", "-i", "anullsrc=r=44100:cl=stereo", "-shortest", "-vf", "fps=25,format=yuv420p",
                "-c:v", "libx264", "-preset", "medium", "-crf", "23", "-c:a", "aac", "-b:a", "32k", out], check=True)
total = sum(s for _, s in lst)
dur = float(subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", out], capture_output=True, text=True).stdout or 0)
with open(os.path.join(ROOT, "docs", "DEMO_VIDEO_SCRIPT.md"), "w", encoding="utf-8") as f:
    f.write(f"# Demo video script (captions only, no voice, no music) - {total} s of segments, rendered file {dur:.0f} s (last frame held)\n\nRendered by `scripts/render_video.py` from real screenshots of `web/` and the slides.\n\n| # | Visual | Caption | Seconds |\n|---|---|---|---|\n")
    for i, (img, cap, sec) in enumerate(SEGMENTS):
        f.write(f"| {i+1} | {img} | {cap} | {sec} |\n")
print(out, total, "s segments,", dur, "s file")
