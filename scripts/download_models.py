#!/usr/bin/env python3
"""Download the model files used by the app. Run this once during setup."""

import hashlib
import json
import shutil
import subprocess
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
MODELS = ROOT / "models"
FILES = [
    (
        "embeddings/model.onnx",
        "https://huggingface.co/sentence-transformers/all-MiniLM-L6-v2/resolve/main/onnx/model_qint8_arm64.onnx",
    ),
    (
        "embeddings/tokenizer.json",
        "https://huggingface.co/sentence-transformers/all-MiniLM-L6-v2/resolve/main/tokenizer.json",
    ),
    (
        "qwen2.5-1.5b-instruct-q4_k_m.gguf",
        "https://huggingface.co/Qwen/Qwen2.5-1.5B-Instruct-GGUF/resolve/main/qwen2.5-1.5b-instruct-q4_k_m.gguf",
    ),
    (
        "embeddings/MODEL_CARD.md",
        "https://huggingface.co/sentence-transformers/all-MiniLM-L6-v2/resolve/main/README.md",
    ),
    (
        "QWEN_MODEL_CARD.md",
        "https://huggingface.co/Qwen/Qwen2.5-1.5B-Instruct-GGUF/resolve/main/README.md",
    ),
    ("APACHE-2.0.txt", "https://www.apache.org/licenses/LICENSE-2.0.txt"),
]


def main():
    if not shutil.which("curl"):
        raise SystemExit("curl is needed for the one-time model download.")
    manifest = []
    for name, url in FILES:
        target = MODELS / name
        target.parent.mkdir(parents=True, exist_ok=True)
        if not target.exists():
            print(f"Downloading {name}…", flush=True)
            temporary = target.with_suffix(target.suffix + ".part")
            subprocess.run(
                [
                    "curl",
                    "--fail",
                    "--location",
                    "--retry",
                    "3",
                    "--connect-timeout",
                    "30",
                    "--output",
                    str(temporary),
                    url,
                ],
                check=True,
            )
            if name.endswith(".gguf"):
                with temporary.open("rb") as stream:
                    if stream.read(4) != b"GGUF":
                        raise RuntimeError("Downloaded chat model is not a GGUF file.")
            temporary.replace(target)
        with target.open("rb") as stream:
            digest = hashlib.file_digest(stream, "sha256").hexdigest()
        manifest.append(
            {"file": name, "source": url, "bytes": target.stat().st_size, "sha256": digest}
        )
        print(f"Ready: {name} ({target.stat().st_size / 1_000_000:.1f} MB)", flush=True)
    (MODELS / "manifest.json").write_text(json.dumps(manifest, indent=2) + "\n")
    print("Models ready. The application can now run offline.")


if __name__ == "__main__":
    main()
