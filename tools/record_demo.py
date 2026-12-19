#!/usr/bin/env python3
"""Optional local demo recorder (requires playwright, say, ffmpeg).

Not needed to run or test BinGate. Records the real local UI with a generated
voiceover and writes demo/bingate-demo.mp4.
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
EXE = os.environ.get(
    "BINGATE_CHROME",
    "/Users/efi/Library/Caches/ms-playwright/chromium-1259/chrome-mac-arm64/Google Chrome for Testing.app/Contents/MacOS/Google Chrome for Testing",
)
URL = os.environ.get("BINGATE_URL", "http://127.0.0.1:8766/")
VOICE = os.environ.get("BINGATE_VOICE", "Samantha")
RATE = os.environ.get("BINGATE_RATE", "205")

SCENES = [
    ("S0_open", "This is BinGate, a selective household sorting coach for apartment residents at a shared bin bank. Everything runs locally with no accounts, no network and no paid API keys. The catalog is a synthetic forty-item fixture, twenty fit and twenty held-out. The rule pack is illustrative for one fictional demo municipality, and impact notes are illustrative, not a verified life-cycle assessment.", "open"),
    ("S1_basket", "On load, the held-out twenty-item basket is shown in two parallel columns. On the left, the always-guess classifier routes six of twenty items to the wrong bin, shown in red. One of them is the compostable PLA cold cup: the word compostable pushes it to the Green Cart, but local rules send PLA to landfill. On the right, the calibrated selective gate accepts twelve items in green with bin, citation and impact note, and abstains on eight in amber.", "basket"),
    ("S2_charts", "Below the counters, the held-out reliability diagram compares observed accuracy with calibrated score per bin. Only the twenty fit items fitted the monotonic remap; the report prints its stored bin edges and counts. The risk-coverage sweep shows every calibrated threshold. Under the default budget of zero point two five, the selected threshold zero point eight six seven accepts twelve items with zero mis-sorts, eight abstentions, coverage sixty percent, and a ninety-five percent upper error bound of zero point two four two, below budget. Lower accuracy bound: zero point seven five eight.", "charts"),
    ("S3_abstain", "Clicking the PLA cup opens its sort card. Because its calibrated score is below the threshold, the card is amber abstain, with no bin assigned. It shows the top confusable path, Green Cart compost, the confidence score and gap, exactly one clarifying question asking whether the cup is labeled PLA or number one PET, and a safe fallback instead of a bin.", "abstain"),
    ("S4_answer", "Answering that the cup is labeled PLA recomputes the classifier with the verified material, recalibrates the score, and clears the threshold. The card promotes to accept with the Grey Cart landfill bin, the exact local rule citation from the rule pack, and the illustrative impact note marked not an LCA. The resolution counter updates. An unsure answer would not clear the threshold and the card would stay abstained with its safe fallback.", "answer"),
    ("S5_budget", "Now change the target error budget to zero point three five. The selected threshold moves down to zero point six one seven, coverage rises to fifteen accepted items, one accepted mis-sort appears, and abstentions fall to five. The twenty fixture labels do not change.", "budget"),
    ("S6_fallback", "Raising the minimum held-out sample above twenty switches to the documented fixed conservative fallback and says so on screen.", "fallback"),
    ("S7_gateoff", "Now reset and toggle the gate off. The PLA cup returns to the raw wrong compost route, proving the gate and its threshold are data-derived.", "gateoff"),
    ("S8_swap", "Finally, swapping the editable rule pack file changes visible citations and routes without code changes. The twenty twenty-seven pilot variant routes labeled PLA to the Green Cart with its own citation. BinGate: local classifier, fit-only calibration, held-out selective gate, one-question resolution, and an editable municipal rule pack. Reproducible offline from the README.", "swap"),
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
        aiff = WORK / f"{idx:02d}_{name}.aiff"
        wav = WORK / f"{idx:02d}_{name}.wav"
        subprocess.run(["say", "-v", VOICE, "-r", RATE, "-o", str(aiff), text], check=True)
        # say writes 22050 Hz mono AIFF; normalize to 44100 Hz WAV so concat
        # demuxing keeps exact durations.
        sh(["ffmpeg", "-y", "-i", str(aiff), "-ar", "44100", "-ac", "1", str(wav)])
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
