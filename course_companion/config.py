from dataclasses import dataclass
from pathlib import Path

PROJECT_DIR = Path(__file__).resolve().parents[1]
SECTIONS = {
    1: "Building AI applications",
    2: "Deployment and automation",
    3: "Data pipelines and retrieval",
    4: "Agents and observability",
}


def section_for(lecture: int) -> int:
    return 1 if lecture <= 31 else 2 if lecture <= 63 else 3 if lecture <= 88 else 4


@dataclass(frozen=True)
class Settings:
    root: Path = PROJECT_DIR
    transcripts: Path = PROJECT_DIR.parent / "transcripts"

    @property
    def data(self) -> Path:
        return self.root / "data"

    @property
    def db(self) -> Path:
        return self.data / "companion.sqlite3"

    @property
    def embedding_model(self) -> Path:
        return self.root / "models" / "embeddings" / "model.onnx"

    @property
    def tokenizer(self) -> Path:
        return self.root / "models" / "embeddings" / "tokenizer.json"

    @property
    def chat_model(self) -> Path:
        return self.root / "models" / "qwen2.5-1.5b-instruct-q4_k_m.gguf"

    def prepare(self) -> None:
        self.data.mkdir(parents=True, exist_ok=True)
