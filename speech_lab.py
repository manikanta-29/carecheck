"""Offline synthetic speech -> ASR -> routing. Install extras listed in LAB.md."""
import json
import math
import subprocess
from time import perf_counter
from clinic import route
from quality import edits, words

CASES = [
    ("please book a new appointment", "book"),
    ("do not book my appointment", "clarify"),
    ("please cancel my appointment", "cancel"),
    ("let me talk to a human", "handoff"),
    ("actually stop i need staff", "handoff"),
    ("can i move my appointment", "move"),
]


def synthesize(text, voice):
    wav = subprocess.run(["espeak-ng", "-v", voice, "-s", "150", "--stdout", text],
                         capture_output=True, check=True).stdout
    raw = subprocess.run(["ffmpeg", "-v", "error", "-i", "pipe:0", "-ar", "16000",
                          "-ac", "1", "-f", "s16le", "pipe:1"],
                         input=wav, capture_output=True, check=True).stdout
    if not raw:
        raise ValueError("Empty audio")
    return raw


def replay(decoder, audio):
    start = perf_counter()
    decoder.start_utt()
    for offset in range(0, len(audio), 640):  # 20 ms frames
        decoder.process_raw(audio[offset:offset+640], False, False)
    decoder.end_utt()
    hyp = decoder.hyp()
    transcript = hyp.hypstr if hyp else ""
    action = route(transcript)
    return transcript, action, round((perf_counter()-start)*1000, 2)


def summarize(rows):
    if not rows or not all(words(r["reference"]) for r in rows):
        raise ValueError("Require nonempty references")
    delays = sorted(r["processing_ms"] for r in rows)
    errors = sum(edits(words(r["reference"]), words(r["transcript"])) for r in rows)
    total = sum(len(words(r["reference"])) for r in rows)
    transfers = [r for r in rows if r["expected"] == "handoff"]
    return dict(turns=len(rows), word_errors=errors, words=total,
                wer=round(errors/total, 4), p95_processing_ms=delays[math.ceil(.95*len(rows))-1],
                text_correct=sum(r["text_action"] == r["expected"] for r in rows),
                speech_correct=sum(r["action"] == r["expected"] for r in rows),
                lost_after_asr=sum(r["text_action"] == r["expected"] != r["action"] for r in rows),
                handoff_hits=sum(r["action"] == "handoff" for r in transfers),
                requested_handoffs=len(transfers))


def main():
    from pocketsphinx import Decoder
    rows = []
    for voice in ["en-us", "en-gb"]:
        for text, expected in CASES:
            audio = synthesize(text, voice)
            transcript, action, ms = replay(Decoder(samprate=16000), audio)
            rows.append(dict(voice=voice, reference=text, expected=expected,
                             text_action=route(text), transcript=transcript, action=action,
                             audio_ms=len(audio)/32, processing_ms=ms))
    print(json.dumps(dict(metrics=summarize(rows), cases=rows), indent=2))


if __name__ == "__main__":
    main()
