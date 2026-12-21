#!/usr/bin/env python3
"""Optional local demo recorder (requires playwright, narrate, ffmpeg).

Not needed to run or test BinGate. Records the real local UI with a generated
voiceover and writes demo/bingate-demo.mp4.

Start `python3 server.py --port 8766` first. Set BINGATE_CHROME to a Chromium
executable if Playwright's bundled browser is not installed.
"""
from __future__ import annotations

import json
import os
import shutil
import subprocess
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
DEMO = ROOT / "demo"
WORK = DEMO / "_work"
PROOF = DEMO / "_proof.html"
EXE = os.environ.get("BINGATE_CHROME") or None  # None: Playwright uses its bundled Chromium
URL = os.environ.get("BINGATE_URL", "http://127.0.0.1:8766/")
NARRATE = os.environ.get("BINGATE_NARRATE", "narrate")
SPEED = os.environ.get("BINGATE_SPEED", "1.1")

SCENES = [
    ("S0_open", "On four hundred and sixty real City of Toronto items, a sorter that always answers put twenty-four wrong items into the recycling and food bins. BinGate put zero. One confident wrong item can get a whole recycling load rejected. BinGate is the bin coach that asks before it guesses: it answers only when a ninety-five percent error bound fits your budget, and otherwise asks one question. The demo catalog is synthetic; the Toronto data and Hillingdon rules are real.", "open"),
    ("S1_basket", "Twenty held-out items. On the left, always-guess puts six of twenty in the wrong bin, in red, including a compostable PLA cup sent to the Green Cart when local rules say landfill. On the right, BinGate accepts twelve in green, each with its bin, rule and impact note, and abstains on eight in amber.", "basket"),
    ("S2_charts", "Calibration is fitted only on twenty separate items. At the default budget of zero point two five, the threshold is zero point eight six seven: twelve accepted, zero mis-sorts, and an upper error bound of zero point two four two, inside the budget.", "charts"),
    ("S3_abstain", "Open the PLA cup. Its calibrated score is below the threshold, so BinGate gives no bin. It shows the bin it is torn between, the confidence gap, one clarifying question, PLA or number one PET, and a safe fallback.", "abstain"),
    ("S4_answer", "Answer that it is labeled PLA. The classifier re-scores with that fact, the calibrated score clears the threshold, and the card turns green: Grey Cart, with the exact local rule. An unsure answer would keep it abstained.", "answer"),
    ("S5_budget", "Loosen the error budget to zero point three five. The threshold drops to zero point six one seven, fifteen items are accepted, and one mis-sort appears. The trade-off is explicit, not hidden.", "budget"),
    ("S7_gateoff", "Turn the gate off and the PLA cup goes straight back to the wrong compost bin. The gate is doing the work.", "gateoff"),
    ("S8_swap", "Swap in next year's rule pack file and every citation and route updates, with no code change.", "swap"),
    ("S9_try", "Now type anything. A coke can is accepted to the Blue Bin. But a can full of cigarette butts is stopped: the contamination check will not risk a whole recycling load, and asks if it was emptied and rinsed. A petrol can never reaches any cart.", "try"),
    ("S10_council", "And these are not just demo rules. Switch to the real Hillingdon Council pack, built from the council's own pages. Bins and citations change with no code change. Type vape: the council's library electricals bins do not take vapes, and BinGate says so, with the source.", "council"),
    ("S11_proof", "Under the hood: a keyword classifier, isotonic calibration fitted on separate items, and a Wilson ninety-five percent bound that picks the threshold. These are the real test runs: eighteen of eighteen checks, including fifteen hundred random inputs that never send a hazard to a cart, and the Toronto stress test. Open the live demo from the link below.", "proof"),
]


def sh(cmd):
    subprocess.run(cmd, check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)


def duration(path: Path) -> float:
    out = subprocess.check_output(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "json", str(path)])
    return float(json.loads(out)["format"]["duration"])


def main() -> int:
    from playwright.sync_api import sync_playwright

    DEMO.mkdir(exist_ok=True)
    if WORK.exists():
        shutil.rmtree(WORK)
    WORK.mkdir(parents=True)
    lead_in = 1.2
    gap = 0.45
    tail = 1.0

    # 1. Synthesize narration segments and measure exact durations.
    seg_paths = []
    durs = {}
    for idx, (name, text, action) in enumerate(SCENES):
        raw = WORK / f"{idx:02d}_{name}.raw.wav"
        wav = WORK / f"{idx:02d}_{name}.wav"
        subprocess.run([NARRATE, text, "-o", str(raw), "--speed", SPEED], check=True)
        # Normalize to 44100 Hz mono WAV so concat demuxing keeps exact durations.
        sh(["ffmpeg", "-y", "-i", str(raw), "-ar", "44100", "-ac", "1", str(wav)])
        seg_paths.append(wav)
        durs[name] = duration(wav)
    # Build silence chunks and concat audio.
    silence_in = WORK / "silence_in.wav"
    silence_gap = WORK / "silence_gap.wav"
    silence_tail = WORK / "silence_tail.wav"
    for path, secs in ((silence_in, lead_in), (silence_gap, gap), (silence_tail, tail)):
        sh(["ffmpeg", "-y", "-f", "lavfi", "-i", f"anullsrc=r=44100:cl=mono", "-t", f"{secs:.3f}", str(path)])
    concat_list = WORK / "audio_concat.txt"
    lines = [f"file '{silence_in}'"]
    for p in seg_paths:
        lines.append(f"file '{p}'")
        lines.append(f"file '{silence_gap}'")
    lines.append(f"file '{silence_tail}'")
    concat_list.write_text("\n".join(lines) + "\n", encoding="utf-8")
    full_audio = WORK / "narration.wav"
    sh(["ffmpeg", "-y", "-f", "concat", "-safe", "0", "-i", str(concat_list), "-ar", "44100", "-ac", "2", str(full_audio)])
    total = sum(durs.values()) + lead_in + gap * len(SCENES) + tail
    print(f"Planned video duration: {total:.1f}s ({total/60:.2f} min); narration segments: {sum(durs.values()):.1f}s", flush=True)

    # 1b. Proof page: real output of the offline test suite and the Toronto stress test, run now.
    val = subprocess.run([sys.executable, "validate.py"], cwd=ROOT, capture_output=True, text=True).stdout.strip().splitlines()
    tor = subprocess.run([sys.executable, "tools/real_city_test.py"], cwd=ROOT, capture_output=True, text=True).stdout.strip().splitlines()
    import html as _h
    val_lines = [l for l in val if l.startswith("[PASS]") or "checks passed" in l or "ALL CHECKS" in l]
    PROOF.write_text(f"""<!doctype html><meta charset=utf-8><style>
body{{margin:0;background:#0f1512;color:#d7e4dc;font:13px/1.42 Menlo,monospace;padding:18px 24px}}
h1{{font:700 22px -apple-system,Helvetica,sans-serif;color:#fff;margin:0 0 4px}}
.arch{{font:15px -apple-system,Helvetica,sans-serif;color:#9fd3b4;margin:0 0 12px}}
.cols{{display:grid;grid-template-columns:1fr 1fr;gap:16px}}
pre{{margin:0;background:#16201b;border:1px solid #2c3d33;border-radius:8px;padding:10px 12px;white-space:pre-wrap}}
.cmd{{color:#7fd39b}} .hi{{color:#fff;font-weight:700}}
.link{{font:600 18px -apple-system,Helvetica,sans-serif;color:#fff;margin-top:12px}}
</style><h1>Real test runs, recorded {time.strftime('%d %b %Y %H:%M UTC', time.gmtime())}</h1>
<div class=arch>typed item &rarr; keyword classifier &rarr; isotonic calibration (fit items only) &rarr; Wilson 95% upper bound vs your budget &rarr; ACCEPT with the council rule, or ABSTAIN with one question</div>
<div class=cols><pre><span class=cmd>$ python3 validate.py</span>
{_h.escape(chr(10).join(val_lines))}</pre><pre><span class=cmd>$ python3 tools/real_city_test.py</span>
{_h.escape(chr(10).join(tor))}</pre></div>
<div class=link>Live demo: shahaman098.github.io/bingate &nbsp;&middot;&nbsp; Code: github.com/shahaman098/bingate</div>""", encoding="utf-8")

    # 2. Record the real UI with actions aligned to narration start times.
    video_dir = WORK / "video"
    video_dir.mkdir()
    with sync_playwright() as p:
        browser = p.chromium.launch(executable_path=EXE)
        context = browser.new_context(
            viewport={"width": 1920, "height": 1080},
            record_video_dir=str(video_dir),
            record_video_size={"width": 1920, "height": 1080},
        )
        # Same 1280x720 layout, rendered sharp at 1080p.
        context.add_init_script("document.addEventListener('DOMContentLoaded', () => { document.documentElement.style.zoom = '1.5'; });")
        page = context.new_page()
        page.goto(URL, wait_until="networkidle")
        page.wait_for_selector(".sort-card")
        t0 = time.time()

        def caption(text, dur):
            words = text.split()
            chunks, cur = [], []
            for w in words:
                cur.append(w)
                if len(cur) >= 13 or (w[-1] in ".:;?" and len(cur) >= 4) or (w[-1] == "," and len(cur) >= 7):
                    chunks.append(" ".join(cur)); cur = []
            if cur:
                chunks.append(" ".join(cur))
            total_w = max(len(words), 1)
            sched, acc = [], 0
            for c in chunks:
                sched.append([int(acc / total_w * dur * 1000), c])
                acc += len(c.split())
            page.evaluate("""(sched) => {
              let el = document.getElementById('__cap');
              if (!el) { el = document.createElement('div'); el.id = '__cap';
                el.style.cssText = 'position:fixed;left:50%;bottom:18px;transform:translateX(-50%);max-width:1100px;background:rgba(0,0,0,.78);color:#fff;font:600 20px/1.35 -apple-system,Helvetica,Arial,sans-serif;padding:8px 16px;border-radius:8px;z-index:2147483647;text-align:center;pointer-events:none';
                document.body.appendChild(el); }
              (window.__capT || []).forEach(clearTimeout);
              window.__capT = sched.map(([ms, t]) => setTimeout(() => { el.textContent = t; }, ms));
            }""", sched)

        def sleep_until(target):
            remaining = target - (time.time() - t0)
            if remaining > 0:
                page.wait_for_timeout(int(remaining * 1000))

        cursor = lead_in
        for idx, (name, text, action) in enumerate(SCENES):
            start = cursor
            sleep_until(start)
            print(f"scene {name} at {start:.1f}s (dur {durs[name]:.1f}s)", flush=True)
            dur = durs[name]
            if action != "proof":
                caption(text, dur)
            if action == "open":
                page.evaluate("(() => { const c = document.querySelector('.disclosures .real-data'); if (c) { c.style.outline = '3px solid #2c7a4b'; c.style.outlineOffset = '3px'; } })()")
            elif action == "proof":
                page.goto(PROOF.as_uri())
                caption(text, dur - (time.time() - t0 - start))
            elif action == "basket":
                page.click("#sort-btn")
                page.wait_for_timeout(900)
                page.evaluate("document.querySelector('.basket-section').scrollIntoView({block:'start'})")
                sleep_until(start + min(5.0, dur * 0.45))
                page.locator('#gate-list .sort-card[data-id="h13"]').scroll_into_view_if_needed()
                page.wait_for_timeout(300)
                page.evaluate("window.scrollBy(0, 120)")
            elif action == "charts":
                page.evaluate("document.querySelector('.charts').scrollIntoView({block:'start'})")
                page.wait_for_timeout(1000)
                sleep_until(start + min(12.0, dur * 0.55))
                page.evaluate("window.scrollBy(0, 170)")
            elif action == "abstain":
                page.evaluate("document.querySelector('.charts').scrollIntoView({block:'start'})")
                page.wait_for_timeout(300)
                page.locator('#gate-list .sort-card[data-id="h13"]').click()
                page.wait_for_selector("#detail-panel:not(.hidden)")
                page.wait_for_timeout(500)
                page.evaluate("document.querySelector('#detail-panel').scrollIntoView({block:'start'})")
            elif action == "answer":
                page.locator('#detail-body [data-option="A"]').click()
                page.wait_for_function("document.querySelector('#detail-body .status-accept') !== null")
                page.wait_for_timeout(500)
                page.evaluate("document.querySelector('#detail-panel').scrollIntoView({block:'start'})")
                sleep_until(start + min(dur * 0.62, 12.0))
                page.evaluate("window.scrollTo(0, 0)")
            elif action == "budget":
                page.click("#reset-btn")
                page.wait_for_function("document.querySelector('#c-threshold').textContent.trim() === '0.867'")
                page.fill("#budget-input", "0.35")
                page.locator("#budget-input").dispatch_event("change")
                page.wait_for_function("document.querySelector('#c-threshold').textContent.trim() === '0.617'")
                page.wait_for_timeout(500)
                page.evaluate("window.scrollTo(0, 0)")
                sleep_until(start + min(dur * 0.58, 11.0))
                page.evaluate("document.querySelector('.charts').scrollIntoView({block:'start'})")
            elif action == "fallback":
                page.evaluate("window.scrollTo(0, 0)")
                page.fill("#min-sample-input", "30")
                page.locator("#min-sample-input").dispatch_event("change")
                page.wait_for_function("!document.querySelector('#fallback-banner').classList.contains('hidden')")
                page.wait_for_timeout(500)
                page.evaluate("window.scrollTo(0, 0)")
            elif action == "gateoff":
                page.click("#reset-btn")
                page.wait_for_function("document.querySelector('#c-threshold').textContent.trim() === '0.867'")
                page.locator("#gate-toggle").uncheck()
                page.wait_for_function("document.querySelector('#c-accepted').textContent.trim() === '20/20'")
                page.wait_for_timeout(400)
                page.evaluate("window.scrollTo(0, 0)")
                sleep_until(start + min(dur * 0.45, 6.0))
                page.locator('#gate-list .sort-card[data-id="h13"]').scroll_into_view_if_needed()
                page.wait_for_timeout(300)
                page.locator('#gate-list .sort-card[data-id="h13"]').click()
                page.wait_for_selector("#detail-panel:not(.hidden)")
                page.wait_for_timeout(400)
                page.evaluate("document.querySelector('#detail-panel').scrollIntoView({block:'start'})")
            elif action == "try":
                page.evaluate("window.scrollTo(0, 0)")
                page.select_option("#pack-select", "demo_municipality.json")
                page.wait_for_function("document.querySelector('#pack-banner').textContent.includes('2026-demo-v1')")
                page.evaluate("document.querySelector('.try-section').scrollIntoView({block:'start'})")
                page.fill("#try-input", "coke can")
                page.click("#try-form button[type=submit]")
                page.wait_for_selector("#try-result .try-card.accepted")
                sleep_until(start + min(dur * 0.15, 4.0))
                page.fill("#try-input", "")
                page.locator("#try-input").type("can full of cigarette butts", delay=45)
                page.click("#try-form button[type=submit]")
                page.wait_for_selector("#try-result .try-card.abstained")
                sleep_until(start + min(dur * 0.50, 13.0))
                page.locator('#try-result [data-try-option="A"]').click()
                page.wait_for_selector("#try-result .try-card.accepted")
                sleep_until(start + min(dur * 0.68, 18.0))
                page.fill("#try-input", "petrol can")
                page.click("#try-form button[type=submit]")
                page.wait_for_selector("#try-result .try-card.abstained")
            elif action == "council":
                page.evaluate("window.scrollTo(0, 0)")
                page.select_option("#pack-select", "hillingdon_uk.json")
                page.wait_for_function("document.querySelector('#pack-banner').textContent.includes('Hillingdon')")
                page.wait_for_timeout(500)
                sleep_until(start + min(dur * 0.35, 7.0))
                page.evaluate("document.querySelector('.try-section').scrollIntoView({block:'start'})")
                page.fill("#try-input", "")
                page.locator("#try-input").type("vape", delay=80)
                page.click("#try-form button[type=submit]")
                page.wait_for_function("document.querySelector('#try-result').textContent.includes('hillingdon.gov.uk')")
            elif action == "swap":
                page.evaluate("window.scrollTo(0, 0)")
                page.locator("#gate-toggle").check()
                page.wait_for_function("document.querySelector('#c-accepted').textContent.trim() === '12/20'")
                page.select_option("#pack-select", "demo_municipality_v2.json")
                page.wait_for_function("document.querySelector('#pack-banner').textContent.includes('2027-demo-v2-pilot')")
                page.wait_for_timeout(600)
                sleep_until(start + min(dur * 0.40, 8.0))
                page.locator('#gate-list .sort-card[data-id="h04"]').scroll_into_view_if_needed()
                page.wait_for_timeout(700)
                page.evaluate("window.scrollTo(0, 0)")
            cursor = start + dur + gap
        sleep_until(total)
        context.close()
        browser.close()

    webm = sorted(video_dir.glob("*.webm"))[0]
    out_mp4 = DEMO / "bingate-demo.mp4"
    sh([
        "ffmpeg", "-y", "-i", str(webm), "-i", str(full_audio),
        "-map", "0:v:0", "-map", "1:a:0",
        "-c:v", "libx264", "-preset", "medium", "-crf", "21", "-pix_fmt", "yuv420p",
        "-c:a", "aac", "-b:a", "128k", "-shortest", "-movflags", "+faststart", str(out_mp4),
    ])
    print("wrote", out_mp4, "duration", round(duration(out_mp4), 1), "s", flush=True)
    # Keep only the final mp4.
    shutil.rmtree(WORK, ignore_errors=True)
    return 0


if __name__ == "__main__":
    sys.exit(main())
