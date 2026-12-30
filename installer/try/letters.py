"""Which parts of Jarvis open their files in a folder with a space and Hindi letters? One after the other, each in a process of its own.

    python letters.py {the folder of Jarvis}     copies the models and piper into a folder of its own and deletes it again"""
import shutil, subprocess, sys, tempfile, time
from pathlib import Path

PARTS = {
    "onnxruntime": "import onnxruntime as o; s = o.InferenceSession(str(top / 'models/wake/silero_vad.onnx'), providers=['CPUExecutionProvider']); print([i.name for i in s.get_inputs()])",
    "wake": "import openwakeword.model as m; w = m.Model(wakeword_models=[str(top / 'models/wake/hey_jarvis_v0.1.onnx')], inference_framework='onnx', melspec_model_path=str(top / 'models/wake/melspectrogram.onnx'), "
            "embedding_model_path=str(top / 'models/wake/embedding_model.onnx')); import numpy as n; print(w.predict(n.zeros(1280, n.int16)))",
    "piper": "sys.path.insert(0, str(top / 'site')); import piper; print(piper.__file__.encode('ascii', 'backslashreplace')); v = piper.PiperVoice.load(str(top / 'models/piper/en_GB-vctk-medium.onnx')); "
             "print(sum(len(c.audio_int16_bytes) for c in v.synthesize('Hello from Jarvis.')), 'bytes of sound')",
    "whisper": "import faster_whisper as f, numpy as n; w = f.WhisperModel(str(top / 'models/whisper-base.en'), device='cpu', compute_type='int8', local_files_only=True); s, i = w.transcribe(n.zeros(16000, n.float32), language='en'); "
               "print(len(list(s)), 'words in silence')",
}
if len(sys.argv) > 2:
    sys.stdout.reconfigure(encoding="utf-8")
    top = Path(sys.argv[2])
    exec(PARTS[sys.argv[1]])
    sys.exit()
jarvis = Path(sys.argv[1])
top = Path(tempfile.mkdtemp(prefix="letters-", dir=Path(__file__).parent)) / "प्रिया शर्मा"
try:
    shutil.copytree(jarvis / "models", top / "models")
    shutil.copytree(jarvis / ".venv/Lib/site-packages/piper", top / "site/piper", ignore=shutil.ignore_patterns("__pycache__"))
    for name in PARTS:
        began = time.monotonic()
        done = subprocess.run([sys.executable, "-B", "-X", "utf8", __file__, name, str(top)], capture_output=True, text=True, encoding="utf-8", errors="replace")
        print(f"{name}: code {done.returncode & 0xFFFFFFFF:#x}, {time.monotonic() - began:.0f} s:", (done.stdout.strip() or "-")[-300:], "|", done.stderr.strip()[-500:] if done.returncode else "", flush=True)
finally:
    shutil.rmtree(top.parent)
