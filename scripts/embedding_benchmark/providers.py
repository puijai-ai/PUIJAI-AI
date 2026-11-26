"""Embedding provider adapters for PUIJAI Phase 1 Benchmark.

Supports 5 providers without ever printing, logging, or fabricating API keys:
1. bge_m3_onnx_int8  : Xenova/bge-m3 onnx/model_int8.onnx (ONNX Runtime INT8 local CPU, batch_size=1)
2. bge_m3_fp32       : BAAI/bge-m3 official FP32 weights (onnx/model.onnx + model.onnx_data, batch_size=1)
3. gemini_embedding  : Google gemini-embedding-001 (1536d & 3072d via google.genai)
4. openai_large      : OpenAI text-embedding-3-large (1536d via openai)
5. cohere_embed_v4   : Cohere embed-v4.0 (1536d via HTTPS /v2/embed)

Memory-safe engineering for constrained host (Drive C: < 0.2 GB free, ~3.9 GB free RAM):
- Uses bit-identical `sentencepiece` tokenization directly (avoids ~1.4 GB torch import commit).
- Streams model artifacts in 4 MB chunks directly to `E:/PUIJAI-AI/.cache/models/`.
- Runs `batch_size = 1` with `enable_cpu_mem_arena = False` to minimize peak RSS without accuracy loss.
"""

from __future__ import annotations

import os
import sys
from abc import ABC, abstractmethod
from pathlib import Path
from typing import Any

import httpx
import numpy as np

from metrics import l2_normalize

ROOT = Path(__file__).resolve().parent.parent.parent
BENCH_DEPS = ROOT / ".bench-deps"
if BENCH_DEPS.exists() and str(BENCH_DEPS) not in sys.path:
    sys.path.append(str(BENCH_DEPS))

MODELS_CACHE = ROOT / ".cache" / "models"
TMP_CACHE = ROOT / ".cache" / "tmp"
MODELS_CACHE.mkdir(parents=True, exist_ok=True)
TMP_CACHE.mkdir(parents=True, exist_ok=True)
os.environ["TEMP"] = str(TMP_CACHE)
os.environ["TMP"] = str(TMP_CACHE)


class ProviderUnavailableError(RuntimeError):
    """Raised cleanly when a provider lacks API key or runtime dependency."""

    def __init__(self, status_code: str, reason: str) -> None:
        super().__init__(reason)
        self.status_code = status_code
        self.reason = reason


def stream_hf_file(repo_id: str, rel_path: str) -> Path:
    """Download a HuggingFace file via native curl.exe onto Drive E: (0 MB Python RAM)."""
    import subprocess

    safe_repo = repo_id.replace("/", "--")
    dest = MODELS_CACHE / safe_repo / rel_path
    if dest.exists() and dest.stat().st_size > 1024:
        return dest

    dest.parent.mkdir(parents=True, exist_ok=True)
    part = dest.with_suffix(dest.suffix + ".part")
    url = f"https://huggingface.co/{repo_id}/resolve/main/{rel_path}"
    cmd = [
        "curl.exe",
        "-L",
        "--ssl-no-revoke",
        "--fail",
        "--retry",
        "3",
        "-C",
        "-",
        "-o",
        str(part),
    ]
    hf_token = os.environ.get("HF_TOKEN")
    if hf_token:
        cmd.extend(["-H", f"Authorization: Bearer {hf_token}"])
    cmd.append(url)

    proc = subprocess.run(cmd, check=False)
    if proc.returncode != 0 or not part.exists() or part.stat().st_size == 0:
        raise RuntimeError(f"curl download failed for {url} (exit={proc.returncode})")
    part.replace(dest)
    return dest


class BgeM3SentencePieceTokenizer:
    """Exact bit-identical XLM-RoBERTa / BGE-M3 tokenizer using sentencepiece directly."""

    def __init__(self, spm_path: Path, max_length: int = 512) -> None:
        import sentencepiece as spm

        self.sp = spm.SentencePieceProcessor()
        self.sp.Load(str(spm_path))
        self.max_length = max_length

    def encode_single(self, text: str) -> tuple[np.ndarray, np.ndarray]:
        pieces = self.sp.EncodeAsIds(text)[: self.max_length - 2]
        # Fairseq / XLM-R mapping: <s>=0, <pad>=1, </s>=2, <unk>=3, piece>0 -> piece+1
        token_ids = [0] + [3 if p == 0 else p + 1 for p in pieces] + [2]
        input_ids = np.asarray([token_ids], dtype=np.int64)
        attention_mask = np.ones_like(input_ids, dtype=np.int64)
        return input_ids, attention_mask


class BaseEmbeddingProvider(ABC):
    provider_key: str
    display_name: str
    model_id: str
    expected_dimension: int
    pricing_usd_per_1m_tokens: float | None = None
    pricing_source_note: str = ""

    @abstractmethod
    def load(self) -> None:
        """Initialize client or load local weights."""

    @abstractmethod
    def embed_texts(self, texts: list[str], input_type: str = "document") -> np.ndarray:
        """Return L2-normalized float32 embeddings of shape (len(texts), dim)."""

    def metadata(self) -> dict[str, Any]:
        return {
            "provider_key": self.provider_key,
            "display_name": self.display_name,
            "model_id": self.model_id,
            "expected_dimension": self.expected_dimension,
            "pricing_usd_per_1m_tokens": self.pricing_usd_per_1m_tokens,
            "pricing_source_note": self.pricing_source_note,
        }


class _BaseOnnxBgeM3Provider(BaseEmbeddingProvider):
    expected_dimension = 1024
    pricing_usd_per_1m_tokens = 0.0

    def __init__(self) -> None:
        self._tokenizer: BgeM3SentencePieceTokenizer | None = None
        self._session: Any = None
        self._input_names: set[str] = set()

    def _init_onnx_session(self, spm_path: Path, onnx_path: Path) -> None:
        try:
            import onnxruntime as ort
        except ImportError as exc:
            raise ProviderUnavailableError(
                "SKIPPED_MISSING_DEPENDENCY",
                f"onnxruntime is not installed: {exc}",
            ) from exc

        self._tokenizer = BgeM3SentencePieceTokenizer(spm_path, max_length=512)
        sess_opts = ort.SessionOptions()
        sess_opts.enable_cpu_mem_arena = False
        sess_opts.enable_mem_pattern = False
        sess_opts.intra_op_num_threads = 6
        sess_opts.inter_op_num_threads = 1
        sess_opts.graph_optimization_level = ort.GraphOptimizationLevel.ORT_DISABLE_ALL
        sess_opts.add_session_config_entry("session.disable_prepacking", "1")
        sess_opts.add_session_config_entry("session.use_external_initializer_file_buffers_directly", "1")
        self._session = ort.InferenceSession(
            str(onnx_path),
            sess_options=sess_opts,
            providers=["CPUExecutionProvider"],
        )
        self._input_names = {inp.name for inp in self._session.get_inputs()}

    def embed_texts(self, texts: list[str], input_type: str = "document") -> np.ndarray:
        assert self._tokenizer is not None and self._session is not None
        vecs: list[np.ndarray] = []
        # batch_size=1 guarantees minimal activation RAM and zero padding distortion
        for text in texts:
            input_ids, attention_mask = self._tokenizer.encode_single(text)
            feed: dict[str, np.ndarray] = {
                "input_ids": input_ids,
                "attention_mask": attention_mask,
            }
            if "token_type_ids" in self._input_names:
                feed["token_type_ids"] = np.zeros_like(input_ids, dtype=np.int64)
            outputs = self._session.run(None, feed)
            # Find the 1024-dim dense representation (either (1, 1024) dense_vecs or (1, seq, 1024) last_hidden_state)
            chosen = None
            for arr in outputs:
                if arr.ndim == 2 and arr.shape[-1] == 1024:
                    chosen = arr[0]
                    break
                if arr.ndim == 3 and arr.shape[-1] == 1024:
                    chosen = arr[0, 0, :]
                    break
            if chosen is None:
                raise RuntimeError(f"Unexpected ONNX output shapes: {[o.shape for o in outputs]}")
            vecs.append(chosen.astype(np.float32))
        return l2_normalize(np.vstack(vecs)).astype(np.float32)


class BgeM3OnnxInt8Provider(_BaseOnnxBgeM3Provider):
    provider_key = "bge_m3_onnx_int8"
    display_name = "BAAI/bge-m3 (ONNX INT8, batch_size=1)"
    model_id = "Xenova/bge-m3 (onnx/model_int8.onnx)"
    pricing_source_note = "Self-hosted open-source ONNX INT8 ($0 API token fee; compute/RAM only)"

    def load(self) -> None:
        from onnx_ext_splitter import convert_inline_onnx_to_external

        spm_path = stream_hf_file("Xenova/bge-m3", "sentencepiece.bpe.model")
        inline_onnx = stream_hf_file("Xenova/bge-m3", "onnx/model_int8.onnx")
        ext_onnx = inline_onnx.parent / "model_int8_ext.onnx"
        convert_inline_onnx_to_external(inline_onnx, ext_onnx)
        self._init_onnx_session(spm_path, ext_onnx)


class BgeM3Fp32Provider(_BaseOnnxBgeM3Provider):
    provider_key = "bge_m3_fp32"
    display_name = "BAAI/bge-m3 (Official FP32 Weights, batch_size=1)"
    model_id = "BAAI/bge-m3 (onnx/model.onnx + model.onnx_data)"
    pricing_source_note = "Self-hosted open-source official FP32 ($0 API token fee; compute/RAM only)"

    def load(self) -> None:
        spm_path = stream_hf_file("BAAI/bge-m3", "onnx/sentencepiece.bpe.model")
        _ = stream_hf_file("BAAI/bge-m3", "onnx/model.onnx_data")
        onnx_path = stream_hf_file("BAAI/bge-m3", "onnx/model.onnx")
        self._init_onnx_session(spm_path, onnx_path)


class GeminiEmbeddingProvider(BaseEmbeddingProvider):
    pricing_usd_per_1m_tokens = None
    pricing_source_note = "BLOCKED_NO_KEY: Verify Google AI / Vertex billing tier when key is supplied"

    def __init__(self, target_dim: int = 1536) -> None:
        self.expected_dimension = target_dim
        self.provider_key = f"gemini_embedding_{target_dim}d"
        self.display_name = f"Google gemini-embedding-001 ({target_dim}d)"
        self.model_id = "gemini-embedding-001"
        self._client = None

    def load(self) -> None:
        api_key = os.environ.get("GEMINI_API_KEY") or os.environ.get("GOOGLE_API_KEY")
        if not api_key:
            raise ProviderUnavailableError(
                "BLOCKED_MISSING_API_KEY",
                "GEMINI_API_KEY and GOOGLE_API_KEY are NOT_SET in environment.",
            )
        from google import genai

        self._client = genai.Client(api_key=api_key)

    def embed_texts(self, texts: list[str], input_type: str = "document") -> np.ndarray:
        from google.genai import types

        assert self._client is not None
        task_type = "RETRIEVAL_QUERY" if input_type == "query" else "RETRIEVAL_DOCUMENT"
        res = self._client.models.embed_content(
            model=self.model_id,
            contents=texts,
            config=types.EmbedContentConfig(
                task_type=task_type,
                output_dimensionality=self.expected_dimension,
            ),
        )
        mat = np.asarray([e.values for e in res.embeddings], dtype=np.float32)
        return l2_normalize(mat).astype(np.float32)


class OpenAIEmbeddingProvider(BaseEmbeddingProvider):
    provider_key = "openai_text_embedding_3_large_1536d"
    display_name = "OpenAI text-embedding-3-large (1536d)"
    model_id = "text-embedding-3-large"
    expected_dimension = 1536
    pricing_usd_per_1m_tokens = 0.13
    pricing_source_note = "Verified OpenAI API pricing: $0.13 per 1M input tokens"

    def __init__(self) -> None:
        self._client = None

    def load(self) -> None:
        api_key = os.environ.get("OPENAI_API_KEY")
        if not api_key:
            raise ProviderUnavailableError(
                "BLOCKED_MISSING_API_KEY",
                "OPENAI_API_KEY is NOT_SET in environment.",
            )
        from openai import OpenAI

        self._client = OpenAI(api_key=api_key)

    def embed_texts(self, texts: list[str], input_type: str = "document") -> np.ndarray:
        assert self._client is not None
        res = self._client.embeddings.create(
            model=self.model_id,
            input=texts,
            dimensions=self.expected_dimension,
        )
        mat = np.asarray([item.embedding for item in res.data], dtype=np.float32)
        return l2_normalize(mat).astype(np.float32)


class CohereEmbeddingProvider(BaseEmbeddingProvider):
    provider_key = "cohere_embed_v4_1536d"
    display_name = "Cohere embed-v4.0 (1536d)"
    model_id = "embed-v4.0"
    expected_dimension = 1536
    pricing_usd_per_1m_tokens = None
    pricing_source_note = "BLOCKED_NO_KEY: Verify Cohere v4 pricing when key is supplied"

    def __init__(self) -> None:
        self._api_key: str | None = None

    def load(self) -> None:
        api_key = os.environ.get("COHERE_API_KEY")
        if not api_key:
            raise ProviderUnavailableError(
                "BLOCKED_MISSING_API_KEY",
                "COHERE_API_KEY is NOT_SET in environment.",
            )
        self._api_key = api_key

    def embed_texts(self, texts: list[str], input_type: str = "document") -> np.ndarray:
        assert self._api_key is not None
        cohere_input_type = "search_query" if input_type == "query" else "search_document"
        resp = httpx.post(
            "https://api.cohere.com/v2/embed",
            headers={
                "Authorization": f"Bearer {self._api_key}",
                "Content-Type": "application/json",
            },
            json={
                "model": self.model_id,
                "texts": texts,
                "input_type": cohere_input_type,
                "embedding_types": ["float"],
                "output_dimension": self.expected_dimension,
            },
            timeout=30.0,
        )
        resp.raise_for_status()
        payload = resp.json()
        mat = np.asarray(payload["embeddings"]["float"], dtype=np.float32)
        return l2_normalize(mat).astype(np.float32)


def get_provider(provider_key: str) -> BaseEmbeddingProvider:
    registry: dict[str, Any] = {
        "bge_m3_onnx_int8": BgeM3OnnxInt8Provider,
        "bge_m3_fp32": BgeM3Fp32Provider,
        "gemini_embedding_1536d": lambda: GeminiEmbeddingProvider(1536),
        "gemini_embedding_3072d": lambda: GeminiEmbeddingProvider(3072),
        "openai_text_embedding_3_large_1536d": OpenAIEmbeddingProvider,
        "cohere_embed_v4_1536d": CohereEmbeddingProvider,
    }
    if provider_key not in registry:
        raise ValueError(f"Unknown provider_key: {provider_key}")
    return registry[provider_key]()
