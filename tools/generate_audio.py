# /// script
# requires-python = ">=3.10"
# dependencies = ["kokoro-onnx==0.6.1", "lameenc==1.9.0", "numpy"]
# ///
"""Generate missing US English clips offline. See README for the model files."""

import re
import sys
from pathlib import Path

import lameenc
import numpy as np
import onnxruntime as ort
from kokoro_onnx import Kokoro

from contextlib import closing
if __package__:
    from .library import ROOT, connect, entries
else:
    from library import ROOT, connect, entries

# Technical names, letter-by-letter abbreviations and verb stress in this vocabulary.
PHONEMES = {
    "asc": "ˈeɪ ˈɛs sˈiː",
    "desc": "dˈiː ˈiː ˈɛs sˈiː",
    "deepeval": "dˈiːp ˈiːvæl",
    "inode": "ˈaɪ nˌoʊd",
    "cloudflared": "klˈaʊdflˌɛɹd",
    "alternate": "ˈɔːltɚnˌeɪt",
    "converse": "kənvˈɜːs",
    "implement": "ˈɪmplɪmˌɛnt",
    "increase": "ɪnkɹˈiːs",
    "permit": "pɚmˈɪt",
    "update": "ʌpdˈeɪt",
    "upgrade": "ʌpɡɹˈeɪd",
}


def encode(samples, rate):
    # Leave headroom and a short lead-in for phone speakers and Bluetooth.
    pcm = np.pad(samples * (27500 / np.max(np.abs(samples))), (rate // 14, rate // 8))
    encoder = lameenc.Encoder()
    encoder.set_in_sample_rate(rate)
    encoder.set_channels(1)
    encoder.set_bit_rate(96)
    encoder.set_quality(2)
    return encoder.encode(pcm.astype("<i2").tobytes()) + encoder.flush()


def synthesize(kokoro, word, voice, male):
    # A lead-in avoids stray consonants at the start of short vowel sounds.
    if word in {"at", "in", "on", "off", "error", "input"}:
        samples, rate = kokoro.create(("Listen. " if male else "Go. ") + word + ".",
                                      voice=voice, speed=0.90, lang="en-us")
        frames = np.max(abs(samples[:len(samples)//240*240].reshape(-1, 240)), axis=1)
        voiced = np.flatnonzero(frames > max(frames) * .014)
        voiced = voiced[(voiced > 30) & (voiced < 100)]
        gap = np.argmax(np.diff(voiced))
        if voiced[gap + 1] - voiced[gap] < 8:
            raise ValueError(f"Check pronunciation manually for {word}")
        return samples[(voiced[gap + 1] - 6)*240:], rate
    return kokoro.create(PHONEMES.get(word, word) + ".", voice=voice,
                         speed=0.93 if male else 0.88, lang="en-us", is_phonemes=word in PHONEMES)


def spoken_sentence(text):
    # Keep the displayed sentence unchanged, even when the voice needs a cue.
    text = text.replace("COUNT(*)", "count star").replace(" > ", " greater than ")
    text = text.replace("/data", "slash data").replace("60001", "sixty thousand one")
    text = text.replace("DeepEval", "Deep E val").replace("Cloudflared", "Cloud flared")
    text = text.replace("an inode", "an eye node")
    text = text.replace("I read an article about API testing.", "I red an article about API testing.")
    text = text.replace("JSON", "Jason").replace("AI-assisted", "AI assisted")
    text = re.sub(r"\b(UI|VS|ID|DESC)\b", lambda m: " ".join(m[0]), text)
    return text


def clips(db):
    items = {}
    for entry in entries(db):
        words = [entry["word"]]
        for field in entry["fields"]:
            if field["depth"] == 0 and field["name"] in {"核心动词", "核心形容词", "核心词", "动词原形", "单数形式"}:
                words.append(field["value"])
            if field["translation"] is not None:
                sentence = field["value"].replace("`", "").strip()
                slug = re.sub("[^a-z0-9]+", "-", sentence.lower()).strip("-")
                key = f"examples/{slug}"
                if items.setdefault(key, sentence) != sentence:
                    raise ValueError(f"Conflicting sentence filenames for {key}")
        for word in words:
            key = " ".join(re.sub(r"[^\w\s-]", " ", word, flags=re.ASCII).lower().split())
            if key:
                items[key] = key
    return items


def generate(models, missing):
    if not missing:
        return
    options = ort.SessionOptions()
    options.intra_op_num_threads = 4
    session = ort.InferenceSession(str(models / "kokoro-v1.0.onnx"), options, providers=["CPUExecutionProvider"])
    kokoro = Kokoro.from_session(session, str(models / "voices-v1.0.bin"))
    bella = kokoro.voices["af_bella"]
    voices = {"female": bella, "male": .7 * kokoro.voices["am_michael"] + .3 * bella}
    for path, text, folder in missing:
        if path.parent.parent.name == "dialogue":
            samples, rate = kokoro.create(text, voice=voices[folder],
                                          speed=.98 if folder == "female" else .94, lang="en-us")
        elif path.parent.name == "examples":
            samples, rate = kokoro.create(spoken_sentence(text), voice=voices[folder],
                                          speed=0.94, lang="en-us")
        else:
            samples, rate = synthesize(kokoro, text, voices[folder], folder == "male")
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(encode(samples, rate))
    print(f"Generated {len(missing)} clips.")


def pending(root=ROOT):
    with closing(connect(root / "learning.sqlite3")) as db:
        items = clips(db)
        turns = db.execute("SELECT lesson_date,position,prompt,reply FROM dialogue_turns").fetchall()
    jobs = []
    for day, position, prompt, reply in turns:
        for part, text, voice in (("prompt", prompt, "female"), ("reply", reply, "male")):
            path = root / "audio" / "dialogue" / day / f"{position}-{part}.mp3"
            if not path.exists():
                jobs.append((path, text, voice))
    for key, text in items.items():
        for folder in ("female", "male"):
            path = root / "audio" / folder / f"{key}.mp3"
            if not path.exists():
                jobs.append((path, text, folder))
    return jobs


if __name__ == "__main__":
    generate(Path(sys.argv[1]), pending())
