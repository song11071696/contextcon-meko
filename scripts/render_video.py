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
 ("01-overview.png", "Static replay of a REAL recorded run: 32 synthetic tickets, 291 real Meko tool calls, 0 real LLM calls (extraction mode).", 7),
 ("02-first-vs-repeat.png", "Measured, first vs repeat: 12.7 s -> 4.2 s, 13.5 -> 5.4 steps (Meko calls + human hand-offs), Tier-2 13/13 -> 2/19 (17 of 19 repeats without Tier-2).", 10),
 ("03-baselines.png", "Modelled, not executed: estimated prompts 96% smaller than a naive all-docs agent; 9 fewer human hand-offs than modelled stateless RAG.", 9),
 ("04-trace-top.png", "Judge trace: 'blank labels on 300 dpi Zebra printers' is NOT in the docs. Ticket T-102 arrives by email.", 9),
 ("05-trace-solver.png", "The solver reads Tier-1's hand-off, the KB is too weak, a human engineer solves it ONCE. Saved: memory + artifact + decision trace.", 10),
 ("06-trace-curator.png", "End of day 1: the curator promotes verified learnings from agent memory to shared team knowledge (memory_promote).", 10),
 ("07-trace-reuse.png", "Day 2, a DIFFERENT agent (live chat bot) gets T-201. knowledgebase_search returns the promoted fix (rerank 0.997).", 10),
 ("08-replies.png", "It fetches the full write-up as an artifact and replies in 3.8 s and 5 steps (all Meko calls). No Tier-2, no human.", 8),
 ("09-tickets.png", "Every ticket, its route and its cost. Green = reused a learning. Click any ticket to see each Meko call with ids and timestamps.", 9),
 ("10-reopened.png", "One answer from the docs was wrong (EU webhook IPs). The customer re-opened; the learning was corrected in place with memory_update.", 10),
 ("11-curation.png", "Self-learning: selflearning_verify replays weak searches after learning. Tracking-CSV: low 0.33 -> high 0.87.", 9),
 ("12-curation-2.png", "Cross-team: an engineering coding agent reads the 4 human-verified fixes support learned, from the same datapack.", 9),
 ("slide-10.png", "16 unit tests (Meko mocked) + 13 live Meko checks. Key stays server-side; logs are scrubbed. Code: github.com/song11071696/contextcon-meko", 9),
]
def frame(img, caption, idx):
    base = Image.new("RGB", (W, H), (14, 17, 22))
    im = Image.open(os.path.join(SH if not img.startswith("slide") else FR, img)).convert("RGB")
    im.thumbnail((W, H - 120 if not img.startswith("slide") else H))
    base.paste(im, ((W - im.width) // 2, 0 if not img.startswith("slide") else (H - im.height) // 2))
    d = ImageDraw.Draw(base, "RGBA")
    lines = textwrap.wrap(caption, 78)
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
with open(os.path.join(ROOT, "docs", "DEMO_VIDEO_SCRIPT.md"), "w") as f:
    f.write(f"# Demo video script (captions only, no voice, no music) - {total} s\n\nRendered by `scripts/render_video.py` from real screenshots of `web/` and the slides.\n\n| # | Visual | Caption | Seconds |\n|---|---|---|---|\n")
    for i, (img, cap, sec) in enumerate(SEGMENTS):
        f.write(f"| {i+1} | {img} | {cap} | {sec} |\n")
print(out, total, "s")
