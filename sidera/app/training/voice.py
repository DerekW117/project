import io
import subprocess
import tempfile
import wave
from pathlib import Path

from app.db.connection import ROOT

MAX_BYTES = 16_000 * 2 * 90 + 1024
WHISPER = ROOT / "data/whisper"


def transcribe(data):
    if len(data) > MAX_BYTES:
        raise ValueError("每段语音限 90 秒")
    try:
        with wave.open(io.BytesIO(data)) as wav:
            valid = (wav.getnchannels(), wav.getframerate(), wav.getsampwidth()) == (1, 16000, 2)
            if not valid or not 1600 <= wav.getnframes() <= 16000 * 90:
                raise ValueError("需要 16 kHz 单声道 WAV 录音")
            if not any(wav.readframes(wav.getnframes())):
                return ""
    except (wave.Error, EOFError) as exc:
        raise ValueError("无法读取录音") from exc
    with tempfile.TemporaryDirectory() as tmp:
        audio = Path(tmp) / "note.wav"
        audio.write_bytes(data)
        subprocess.run([str(WHISPER / "build/bin/whisper-cli"), "-m", str(WHISPER / "ggml-large-v3-turbo-q5_0.bin"),
                        "-f", str(audio), "-l", "zh",
                        "--prompt", "以下是简体中文的财经新闻标注，保留公司名称、数字和英文缩写。",
                        "-otxt", "-of", str(audio), "-np"],
                       check=True, capture_output=True, timeout=120)
        return Path(str(audio) + ".txt").read_text().strip()
