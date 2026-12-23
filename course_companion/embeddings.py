"""Encode text with a local MiniLM model through ONNX Runtime."""

import threading
from pathlib import Path

import numpy as np


class Embedder:
    def __init__(self, model: Path, tokenizer: Path):
        self.model_path = model
        self.tokenizer_path = tokenizer
        self._session = None
        self._tokenizer = None
        self._lock = threading.RLock()

    def _load(self):
        if self._session is not None:
            return
        if not self.model_path.is_file() or not self.tokenizer_path.is_file():
            raise FileNotFoundError(
                "Embedding files are missing. Run scripts/download_models.py once during setup."
            )
        import onnxruntime as ort
        from tokenizers import Tokenizer

        ort.disable_telemetry_events()
        options = ort.SessionOptions()
        options.intra_op_num_threads = 4
        options.inter_op_num_threads = 1
        options.log_severity_level = 3
        self._session = ort.InferenceSession(
            str(self.model_path), options, providers=["CPUExecutionProvider"]
        )
        self._tokenizer = Tokenizer.from_file(str(self.tokenizer_path))
        self._tokenizer.enable_truncation(max_length=256)
        self._tokenizer.enable_padding(pad_id=0, pad_token="[PAD]")

    def encode(self, texts: list[str], progress=None) -> np.ndarray:
        if not texts:
            return np.empty((0, 384), dtype=np.float32)
        with self._lock:
            self._load()
            output = []
            names = {i.name for i in self._session.get_inputs()}
            for start in range(0, len(texts), 24):
                encoded = self._tokenizer.encode_batch(texts[start : start + 24])
                ids = np.asarray([e.ids for e in encoded], dtype=np.int64)
                mask = np.asarray([e.attention_mask for e in encoded], dtype=np.int64)
                inputs = {"input_ids": ids, "attention_mask": mask}
                if "token_type_ids" in names:
                    inputs["token_type_ids"] = np.zeros_like(ids)
                hidden = self._session.run(None, inputs)[0]
                expanded = mask[..., None].astype(np.float32)
                pooled = (hidden * expanded).sum(axis=1) / expanded.sum(axis=1).clip(min=1)
                pooled /= np.linalg.norm(pooled, axis=1, keepdims=True).clip(min=1e-12)
                output.append(pooled.astype(np.float32))
                if progress:
                    progress(min(start + 24, len(texts)), len(texts))
            return np.vstack(output)
