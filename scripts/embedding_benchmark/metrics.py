"""Retrieval evaluation metrics and Thai Hybrid RAG scoring (FTS + pg_trgm + RRF).

Matches the retrieval logic defined in database/migrations/0003_hybrid_rag_functions.sql:
1. Dense cosine similarity over L2-normalized embeddings
2. Thai pre-tokenized Full-Text Search (pythainlp `newmm` + PUIJAI mental-health lexicon)
3. PostgreSQL-compatible `pg_trgm` character trigram similarity fallback (>= 0.15)
4. Reciprocal Rank Fusion (RRF, k=60)
"""

from __future__ import annotations

import math
import re
from collections import Counter
from typing import Iterable

import numpy as np
from pythainlp.corpus.common import thai_words
from pythainlp.tokenize import word_tokenize
from pythainlp.util import dict_trie

DOMAIN_LEXICON = {
    "นอนไม่หลับ",
    "ทำร้ายตัวเอง",
    "ฆ่าตัวตาย",
    "ซึมเศร้า",
    "หมดไฟ",
    "สายด่วนสุขภาพจิต",
    "เป็นภาระ",
    "ใจสั่น",
    "หายใจไม่อิ่ม",
    "ตื่นตระหนก",
    "แพนิก",
    "บัตรทอง",
    "ประกันสังคม",
    "ยาต้านเศร้า",
    "ข้อความสั่งลา",
    "เก็บตัว",
    "ลบบัญชี",
    "ส่งออกข้อมูล",
    "ความยินยอม",
    "นาฬิกาชีวภาพ",
    "เมลาโทนิน",
    "สะมาริตันส์",
}

_CUSTOM_TRIE = dict_trie(set(thai_words()) | DOMAIN_LEXICON)
_NON_ALNUM_TH_RE = re.compile(r"[^\u0E00-\u0E7Fa-zA-Z0-9]+")


def tokenize_thai_search_tokens(text: str) -> list[str]:
    """Segment Thai/English text into space-delimited search tokens for FTS."""
    raw_tokens = word_tokenize(text.lower(), custom_dict=_CUSTOM_TRIE, engine="newmm", keep_whitespace=False)
    cleaned: list[str] = []
    for tok in raw_tokens:
        t = _NON_ALNUM_TH_RE.sub("", tok).strip()
        if len(t) >= 2 or t.isdigit():
            cleaned.append(t)
    return cleaned


def extract_pg_trigrams(text: str) -> set[str]:
    """Approximate PostgreSQL pg_trgm word-padded character trigrams."""
    normalized = " ".join(_NON_ALNUM_TH_RE.sub(" ", text.lower()).split())
    if not normalized:
        return set()
    padded = f"  {normalized} "
    return {padded[i : i + 3] for i in range(max(0, len(padded) - 2))}


def pg_trgm_similarity(a: str, b: str) -> float:
    ta = extract_pg_trigrams(a)
    tb = extract_pg_trigrams(b)
    if not ta or not tb:
        return 0.0
    inter = len(ta & tb)
    union = len(ta | tb)
    return inter / union if union else 0.0


class ThaiLexicalIndex:
    """In-memory equivalent of Postgres `search_tokens` FTS + `pg_trgm` lexical branch."""

    def __init__(self, doc_ids: list[str], texts: list[str]) -> None:
        self.doc_ids = doc_ids
        self.texts = texts
        self.doc_tokens = [tokenize_thai_search_tokens(t) for t in texts]
        self.doc_trigrams = [extract_pg_trigrams(t) for t in texts]
        self.n_docs = len(doc_ids)
        self.avg_dl = sum(len(toks) for toks in self.doc_tokens) / max(1, self.n_docs)
        df: Counter[str] = Counter()
        for toks in self.doc_tokens:
            for term in set(toks):
                df[term] += 1
        self.idf = {
            term: math.log(1.0 + (self.n_docs - freq + 0.5) / (freq + 0.5))
            for term, freq in df.items()
        }

    def rank(self, query_text: str, top_k: int = 20, trgm_threshold: float = 0.15) -> list[tuple[str, float]]:
        q_tokens = tokenize_thai_search_tokens(query_text)
        q_trigrams = extract_pg_trigrams(query_text)
        k1, b = 1.5, 0.75

        scored: list[tuple[str, float]] = []
        for idx, doc_id in enumerate(self.doc_ids):
            d_toks = self.doc_tokens[idx]
            tf = Counter(d_toks)
            dl = len(d_toks)
            bm25 = 0.0
            for qt in q_tokens:
                if qt in tf:
                    f = tf[qt]
                    bm25 += self.idf.get(qt, 0.0) * (f * (k1 + 1.0)) / (f + k1 * (1.0 - b + b * dl / max(1.0, self.avg_dl)))

            d_trgm = self.doc_trigrams[idx]
            union = len(q_trigrams | d_trgm)
            trgm = (len(q_trigrams & d_trgm) / union) if union else 0.0

            # Mirror 0003_hybrid_rag_functions.sql WHERE predicate
            if bm25 > 0.0 or trgm >= trgm_threshold:
                # Combine BM25 normalized score and trigram score cleanly
                lex_score = max(bm25 / (bm25 + 1.0) if bm25 > 0.0 else 0.0, trgm)
                scored.append((doc_id, lex_score))

        scored.sort(key=lambda x: x[1], reverse=True)
        return scored[:top_k]


def rrf_fuse(
    dense_ranking: list[tuple[str, float]],
    lexical_ranking: list[tuple[str, float]],
    rrf_k: int = 60,
    top_k: int = 10,
) -> list[str]:
    """Reciprocal Rank Fusion (k=60) matching private.match_knowledge_chunks()."""
    scores: dict[str, float] = {}
    dense_sim: dict[str, float] = {doc_id: sim for doc_id, sim in dense_ranking}
    for rank_idx, (doc_id, _) in enumerate(dense_ranking, start=1):
        scores[doc_id] = scores.get(doc_id, 0.0) + 1.0 / (rrf_k + rank_idx)
    for rank_idx, (doc_id, _) in enumerate(lexical_ranking, start=1):
        scores[doc_id] = scores.get(doc_id, 0.0) + 1.0 / (rrf_k + rank_idx)

    ordered = sorted(scores.keys(), key=lambda d: (scores[d], dense_sim.get(d, 0.0)), reverse=True)
    return ordered[:top_k]


def recall_at_k(ranked_ids: list[str], relevant: dict[str, int], k: int = 5) -> float:
    if not relevant:
        return 0.0
    hits = sum(1 for doc_id in ranked_ids[:k] if relevant.get(doc_id, 0) > 0)
    return hits / len(relevant)


def mrr_at_k(ranked_ids: list[str], relevant: dict[str, int], k: int = 10) -> float:
    for rank_idx, doc_id in enumerate(ranked_ids[:k], start=1):
        if relevant.get(doc_id, 0) > 0:
            return 1.0 / rank_idx
    return 0.0


def ndcg_at_k(ranked_ids: list[str], relevant: dict[str, int], k: int = 10) -> float:
    dcg = 0.0
    for rank_idx, doc_id in enumerate(ranked_ids[:k], start=1):
        rel = relevant.get(doc_id, 0)
        if rel > 0:
            dcg += (2**rel - 1) / math.log2(rank_idx + 1)
    ideal_rels = sorted(relevant.values(), reverse=True)[:k]
    idcg = sum((2**rel - 1) / math.log2(rank_idx + 1) for rank_idx, rel in enumerate(ideal_rels, start=1))
    return (dcg / idcg) if idcg > 0 else 0.0


def summarize_metrics(
    rankings_by_qid: dict[str, list[str]],
    ground_truth: dict[str, dict[str, int]],
) -> dict[str, float]:
    r5: list[float] = []
    mrr10: list[float] = []
    ndcg10: list[float] = []
    for qid, rel in ground_truth.items():
        ranked = rankings_by_qid.get(qid, [])
        r5.append(recall_at_k(ranked, rel, k=5))
        mrr10.append(mrr_at_k(ranked, rel, k=10))
        ndcg10.append(ndcg_at_k(ranked, rel, k=10))
    return {
        "recall_at_5": round(float(np.mean(r5)), 4),
        "mrr_at_10": round(float(np.mean(mrr10)), 4),
        "ndcg_at_10": round(float(np.mean(ndcg10)), 4),
    }


def dense_rank_matrix(query_vec: np.ndarray, doc_matrix: np.ndarray, doc_ids: list[str], top_k: int = 20) -> list[tuple[str, float]]:
    """Cosine similarity ranking assuming L2-normalized vectors."""
    sims = doc_matrix @ query_vec
    order = np.argsort(-sims)[:top_k]
    return [(doc_ids[int(i)], float(sims[int(i)])) for i in order]


def l2_normalize(mat: np.ndarray) -> np.ndarray:
    norms = np.linalg.norm(mat, axis=-1, keepdims=True)
    norms = np.where(norms == 0.0, 1.0, norms)
    return mat / norms


def percentile_stats(latencies_ms: Iterable[float]) -> dict[str, float]:
    arr = np.asarray(list(latencies_ms), dtype=np.float64)
    if arr.size == 0:
        return {"p50_ms": 0.0, "p95_ms": 0.0, "p99_ms": 0.0, "mean_ms": 0.0}
    return {
        "p50_ms": round(float(np.percentile(arr, 50)), 2),
        "p95_ms": round(float(np.percentile(arr, 95)), 2),
        "p99_ms": round(float(np.percentile(arr, 99)), 2),
        "mean_ms": round(float(np.mean(arr)), 2),
    }

