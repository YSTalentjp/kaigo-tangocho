#!/usr/bin/env python3
"""
Generate high-clarity Japanese MP3 audio files for all 500 Kaigo Fukushishi
vocabulary cards (both term audio/t/NNN.mp3 and explanation audio/m/NNN.mp3)
using Microsoft Edge Neural TTS (ja-JP-NanamiNeural).

Usage:
    python scripts/generate_audio.py
"""

import asyncio
import json
import re
import sys
from pathlib import Path

import edge_tts

ROOT = Path(__file__).resolve().parent.parent
HTML_PATH = ROOT / "index.html"
TERM_DIR = ROOT / "audio" / "t"
MEAN_DIR = ROOT / "audio" / "m"

VOICE = "ja-JP-NanamiNeural"
CONCURRENCY = 12
RETRIES = 4

# Phonetic normalization for medical / Kaigo terms often misread by Japanese TTS
PHONETIC_FIXES = [
    ("口腔", "こうくう"),
    ("発赤", "ほっせき"),
    ("清拭", "せいしき"),
    ("褥瘡", "じょくそう"),
    ("喀痰", "かくたん"),
    ("嚥下", "えんげ"),
    ("誤嚥", "ごえん"),
    ("咀嚼", "そしゃく"),
    ("浮腫", "ふしゅ"),
    ("端座位", "たんざい"),
    ("仰臥位", "ぎょうがい"),
    ("側臥位", "そくがい"),
    ("腹臥位", "ふくがい"),
    ("半座位", "はんざい"),
    ("起坐位", "きざい"),
    ("片麻痺", "かたまひ"),
    ("対麻痺", "ついまひ"),
    ("単麻痺", "たんまひ"),
    ("貼付", "ちょうふ"),
    ("摘便", "てきべん"),
    ("経鼻", "けいび"),
    ("経管", "けいかん"),
    ("間欠", "かんけつ"),
    ("痙攣", "けいれん"),
    ("拘縮", "こうしゅく"),
    ("廃用", "はいよう"),
    ("徘徊", "はいかい"),
    ("保佐", "ほさ"),
    ("姻族", "いんぞく"),
    ("居宅", "きょたく"),
    ("通所", "つうしょ"),
    ("義歯", "ぎし"),
    ("SpO2", "エスピーオーツー"),
    ("BPSD", "ビーピーエスディー"),
    ("IADL", "アイエーディーエル"),
    ("ADL", "エーディーエル"),
    ("QOL", "キューオーエル"),
    ("BCP", "ビーシーピー"),
    ("DWAT", "ディーワット"),
    ("ICF", "アイシーエフ"),
    ("AED", "エーイーディー"),
    ("ADHD", "エーディーエイチディー"),
    ("ASD", "エーエスディー"),
    ("COPD", "シーオーピーディー"),
]

RUBY_RE = re.compile(r"\[([^|\]]+)\|[^\]]+\]")


def strip_ruby(s: str) -> str:
    return RUBY_RE.sub(r"\1", s)


def normalize_ja(text: str) -> str:
    t = text.strip()
    for src, dst in PHONETIC_FIXES:
        t = t.replace(src, dst)
    return t


async def synth_one(sem: asyncio.Semaphore, text: str, out_path: Path) -> bool:
    if out_path.exists() and out_path.stat().st_size > 500:
        return True
    async with sem:
        for attempt in range(1, RETRIES + 1):
            try:
                tmp = out_path.with_suffix(".tmp.mp3")
                comm = edge_tts.Communicate(text, VOICE)
                await comm.save(str(tmp))
                if tmp.exists() and tmp.stat().st_size > 500:
                    tmp.replace(out_path)
                    return True
            except Exception as exc:
                if attempt == RETRIES:
                    print(f"[FAIL] {out_path.name}: {exc}", file=sys.stderr, flush=True)
                else:
                    await asyncio.sleep(0.8 * attempt)
        return False


async def main():
    html = HTML_PATH.read_text(encoding="utf-8")
    m = re.search(r'<script id="data" type="application/json">(.*?)</script>', html, re.S)
    if not m:
        raise RuntimeError("Could not find #data JSON in index.html")
    cards = json.loads(m.group(1))["cards"]

    TERM_DIR.mkdir(parents=True, exist_ok=True)
    MEAN_DIR.mkdir(parents=True, exist_ok=True)

    sem = asyncio.Semaphore(CONCURRENCY)
    jobs = []
    for i, c in enumerate(cards):
        fid = f"{i:03d}.mp3"
        term_text = normalize_ja(c[7])
        mean_text = normalize_ja(strip_ruby(c[4]))
        jobs.append((term_text, TERM_DIR / fid))
        jobs.append((mean_text, MEAN_DIR / fid))

    total = len(jobs)
    done = 0
    failed = 0

    async def runner(text: str, out: Path):
        nonlocal done, failed
        ok = await synth_one(sem, text, out)
        done += 1
        if not ok:
            failed += 1
        if done % 100 == 0 or done == total:
            print(f"Progress: {done}/{total} (failed: {failed})", flush=True)

    await asyncio.gather(*(runner(t, p) for t, p in jobs))

    total_bytes = sum(f.stat().st_size for f in TERM_DIR.glob("*.mp3")) + sum(
        f.stat().st_size for f in MEAN_DIR.glob("*.mp3")
    )
    print(
        f"DONE: terms={len(list(TERM_DIR.glob('*.mp3')))}, "
        f"meanings={len(list(MEAN_DIR.glob('*.mp3')))}, "
        f"failed={failed}, total_size={total_bytes / (1024 * 1024):.2f} MB",
        flush=True,
    )
    if failed:
        sys.exit(1)


if __name__ == "__main__":
    asyncio.run(main())
