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

ROOT = Path(__file__).resolve().parents[1]
WORD = re.compile(r"^(?:### (?:\d+\.\s*)?|- (?:核心动词|核心形容词|核心词|动词原形|单数形式)：)(.+)$", re.M)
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


def main(models):
    output = ROOT / "audio"
    output.mkdir(exist_ok=True)
    markdown = (ROOT / "英语学习.md").read_text(encoding="utf-8")
    words = {" ".join(re.sub(r"[^\w\s-]", " ", w, flags=re.ASCII).lower().split())
             for w in WORD.findall(markdown)}
    missing = [(w, folder) for folder in ("female", "male") for w in sorted(words)
               if w and not (output / folder / f"{w}.mp3").exists()]
    if not missing:
        return
    options = ort.SessionOptions()
    options.intra_op_num_threads = 4
    session = ort.InferenceSession(str(models / "kokoro-v1.0.onnx"), options, providers=["CPUExecutionProvider"])
    kokoro = Kokoro.from_session(session, str(models / "voices-v1.0.bin"))
    bella = kokoro.voices["af_bella"]
    voices = {"female": bella, "male": .7 * kokoro.voices["am_michael"] + .3 * bella}
    for word, folder in missing:
        samples, rate = synthesize(kokoro, word, voices[folder], folder == "male")
        (output / folder).mkdir(exist_ok=True)
        (output / folder / f"{word}.mp3").write_bytes(encode(samples, rate))
    print(f"Generated {len(missing)} clips.")


if __name__ == "__main__":
    main(Path(sys.argv[1]))
