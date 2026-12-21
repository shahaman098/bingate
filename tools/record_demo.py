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
EXE = os.environ.get("BINGATE_CHROME") or None  # None: Playwright uses its bundled Chromium
URL = os.environ.get("BINGATE_URL", "http://127.0.0.1:8766/")
NARRATE = os.environ.get("BINGATE_NARRATE", "narrate")
SPEED = os.environ.get("BINGATE_SPEED", "1.1")

SCENES = [
    ("S0_open", "Shared bins get ruined by confident wrong guesses. BinGate is a sorting coach that knows when not to answer. It runs fully offline, with no accounts and no API keys. The forty-item catalog and the Riverton rule pack are synthetic demo data, and impact notes are illustrative, not a life-cycle assessment.", "open"),
    ("S1_basket", "Here are twenty held-out items. On the left, an always-guess classifier puts six of twenty in the wrong bin, in red. One is the compostable PLA cup: the word compostable pushes it to the Green Cart, but local rules send PLA to landfill. On the right, BinGate's calibrated gate accepts twelve items in green, each with its bin, rule citation and impact note, and abstains on eight in amber.", "basket"),
    ("S2_charts", "The calibration remap is fitted only on twenty separate fit items. At the default error budget of zero point two five, the gate picks threshold zero point eight six seven: twelve accepted, zero mis-sorts, and a ninety-five percent upper error bound of zero point two four two, inside the budget.", "charts"),
    ("S3_abstain", "Open the PLA cup. Its calibrated score is below the threshold, so BinGate gives no bin. It shows the bin it is torn between, the confidence gap, one clarifying question, PLA or number one PET, and a safe fallback.", "abstain"),
    ("S4_answer", "Answer that it is labeled PLA. The classifier re-scores with that fact, the calibrated score clears the threshold, and the card turns green: Grey Cart, with the exact local rule. An unsure answer would keep it abstained.", "answer"),
    ("S5_budget", "Loosen the error budget to zero point three five. The threshold drops to zero point six one seven, fifteen items are accepted, and one mis-sort appears. The trade-off is explicit, not hidden.", "budget"),
    ("S7_gateoff", "Turn the gate off and the PLA cup goes straight back to the wrong compost bin. The gate is doing the work.", "gateoff"),
    ("S8_swap", "Swap in the twenty twenty-seven rule pack file and every citation and route updates, with no code changes.", "swap"),
    ("S9_try", "Now type anything. A coke can is accepted to the Blue Bin with its rule. But a can full of cigarette butts is stopped: the contamination check will not risk a whole recycling load, and asks if it was emptied and rinsed. Say yes, and it is accepted. A petrol can never reaches any cart.", "try"),
    ("S10_council", "And these are not just demo rules. Switch to the real Hillingdon Council pack, built from the council's own pages. Bins and citations change with no code change. Type vape: the council's library electricals bins do not take vapes, and BinGate says so, with the source. And on four hundred and sixty real City of Toronto items it never saw, always answering put twenty-four wrong items into the recycling and food bins. BinGate put zero. Eighteen offline tests, and a live demo you can open from the link below.", "council"),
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

    # 2. Record the real UI with actions aligned to narration start times.
    video_dir = WORK / "video"
    video_dir.mkdir()
    with sync_playwright() as p:
        browser = p.chromium.launch(executable_path=EXE)
        context = browser.new_context(
            viewport={"width": 1280, "height": 720},
            record_video_dir=str(video_dir),
            record_video_size={"width": 1280, "height": 720},
        )
        page = context.new_page()
        page.goto(URL, wait_until="networkidle")
        page.wait_for_selector(".sort-card")
        t0 = time.time()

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
            if action == "open":
                pass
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
                # The Toronto sentence starts about 58% into this scene: show the header chip that carries it.
                sleep_until(start + dur * 0.58)
                page.evaluate("window.scrollTo({top: 0, behavior: 'smooth'})")
                page.evaluate("(() => { const c = document.querySelector('.disclosures .real-data'); if (c) { c.style.outline = '3px solid #2c7a4b'; c.style.outlineOffset = '3px'; } })()")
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
        "-c:v", "libx264", "-preset", "medium", "-crf", "24", "-pix_fmt", "yuv420p",
        "-c:a", "aac", "-b:a", "128k", "-shortest", "-movflags", "+faststart", str(out_mp4),
    ])
    print("wrote", out_mp4, "duration", round(duration(out_mp4), 1), "s", flush=True)
    # Keep only the final mp4.
    shutil.rmtree(WORK, ignore_errors=True)
    return 0


if __name__ == "__main__":
    sys.exit(main())
