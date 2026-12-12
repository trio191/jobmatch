"""Text embeddings for semantic matching.

Default: fastembed with BAAI/bge-small-en-v1.5 (small ONNX model, runs on CPU,
free, ~130 MB download on first use). If fastembed or the model download is not
available, a dependency-free hashing embedder is used instead, so the app still
works anywhere (results are a bit less smart).
"""

import logging
import re
import threading
import zlib

import numpy as np

from ..config import get_settings

log = logging.getLogger(__name__)

HASH_DIM = 512


class HashEmbedder:
    name = "hash"
    dim = HASH_DIM
    # cosine values from this embedder are low; these map them to a 0..1 score
    sim_low, sim_high = 0.02, 0.42

    _token = re.compile(r"[a-z0-9+#.]+")

    def _tokens(self, text: str) -> list[str]:
        toks = [t.strip(".") for t in self._token.findall(text.lower())]
        toks = [t for t in toks if len(t) > 1 and t not in _STOP]
        return toks + [f"{a}_{b}" for a, b in zip(toks, toks[1:])]

    def embed(self, texts: list[str]) -> np.ndarray:
        out = np.zeros((len(texts), self.dim), dtype=np.float32)
        for i, text in enumerate(texts):
            counts: dict[int, float] = {}
            for tok in self._tokens(text):
                h = zlib.crc32(tok.encode())
                idx = h % self.dim
                sign = 1.0 if (h >> 16) & 1 else -1.0
                counts[idx] = counts.get(idx, 0.0) + sign
            for idx, c in counts.items():
                out[i, idx] = np.sign(c) * (1 + np.log(abs(c))) if c else 0
        norms = np.linalg.norm(out, axis=1, keepdims=True)
        norms[norms == 0] = 1
        return out / norms


class FastEmbedder:
    name = "fastembed"
    # bge models give fairly high cosine even for unrelated text, so the useful band is narrow
    sim_low, sim_high = 0.55, 0.88

    def __init__(self, model_name: str):
        from fastembed import TextEmbedding  # imported lazily: optional dependency

        self.model = TextEmbedding(model_name)
        probe = next(iter(self.model.embed(["probe"])))
        self.dim = int(len(probe))

    def embed(self, texts: list[str]) -> np.ndarray:
        if not texts:
            return np.zeros((0, self.dim), dtype=np.float32)
        vecs = np.array(list(self.model.embed(texts, batch_size=64)), dtype=np.float32)
        norms = np.linalg.norm(vecs, axis=1, keepdims=True)
        norms[norms == 0] = 1
        return vecs / norms


_STOP = set(
    "the and for with you our are will this that from have your who what about can all their they has its was "
    "been not but more into such other also any per etc within across team work working company role job "
    "join looking we us an be or of to in on at as is it by".split()
)

_lock = threading.Lock()
_embedder = None


def get_embedder():
    global _embedder
    if _embedder is not None:
        return _embedder
    with _lock:
        if _embedder is not None:
            return _embedder
        s = get_settings()
        backend = s.embedding_backend.lower()
        if backend in ("auto", "fastembed"):
            try:
                _embedder = FastEmbedder(s.embedding_model)
                log.info("Embeddings: fastembed (%s, dim=%s)", s.embedding_model, _embedder.dim)
                return _embedder
            except Exception as e:  # noqa: BLE001
                if backend == "fastembed":
                    raise
                log.warning("fastembed unavailable (%s); falling back to hash embeddings", e)
        _embedder = HashEmbedder()
        log.info("Embeddings: hash (dim=%s)", _embedder.dim)
        return _embedder


def to_bytes(vec: np.ndarray) -> bytes:
    return np.asarray(vec, dtype=np.float32).tobytes()


def from_bytes(b: bytes | None) -> np.ndarray | None:
    if not b:
        return None
    return np.frombuffer(b, dtype=np.float32)


def job_text(title: str, skills: list[str], tags: list[str], description: str) -> str:
    return f"{title}. {title}. Skills: {', '.join(skills)}. {' '.join(tags)}. {description[:1500]}"


def profile_text(headline: str, titles: list[str], skills: list[str], summary: str, cv_text: str) -> str:
    t = ", ".join(titles)
    return f"{headline}. {t}. {t}. Skills: {', '.join(skills)}. {summary} {cv_text[:1500]}"


def similarity_to_score(cos: np.ndarray, embedder=None) -> np.ndarray:
    e = embedder or get_embedder()
    return np.clip((cos - e.sim_low) / (e.sim_high - e.sim_low), 0.0, 1.0)
