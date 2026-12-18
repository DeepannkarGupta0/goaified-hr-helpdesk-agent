"""Lightweight RAG store: markdown policy chunks + hashed bag-of-words vectors.

Simple, dependency-free vector store for the assignment. Swap `HashedVectorStore`
for Chroma/pgvector in production; the retriever interface stays the same.
"""
from __future__ import annotations

import hashlib
import math
import re
from pathlib import Path

from .config import POLICY_DIR

DIM = 512
STOPWORDS = {
    "a", "an", "the", "is", "are", "was", "were", "be", "been", "to", "of",
    "in", "on", "for", "at", "by", "with", "and", "or", "if", "then", "do",
    "does", "did", "i", "we", "you", "my", "our", "your", "can", "could",
    "should", "would", "what", "how", "when", "where", "which", "who", "whom",
    "this", "that", "these", "those", "it", "its", "as", "from", "about",
    "please", "tell", "me", "am", "get", "per", "many", "much", "need",
    "want", "know", "give", "there", "any",
}
# Generic words not useful for sentence matching (but still fine for retrieval).
GENERIC_QUERY_WORDS = STOPWORDS | {
    "policy", "policies", "company", "year", "years", "employee", "employees",
}
TOKEN_RE = re.compile(r"[a-z0-9]+")


def stem_token(t: str) -> str:
    if len(t) > 4 and t.endswith("ies"):
        return t[:-3] + "y"
    if len(t) > 4 and t.endswith("es") and t.endswith(("sses", "shes", "ches", "xes")):
        return t[:-2]
    if len(t) > 3 and t.endswith("s") and not t.endswith("ss"):
        return t[:-1]
    return t


def tokenize(text: str, for_query: bool = False) -> list[str]:
    drop = GENERIC_QUERY_WORDS if for_query else STOPWORDS
    out = []
    for t in TOKEN_RE.findall((text or "").lower()):
        if len(t) <= 1 or t in drop:
            continue
        out.append(t)  # embeddings stem separately; sentence matching uses stems below
    return out


def embed(text: str) -> list[float]:
    """Deterministic hashed bag-of-words vector (512 dims, L2-normalised)."""
    vec = [0.0] * DIM
    counts: dict[str, int] = {}
    for tok in tokenize(text):
        stem = stem_token(tok)
        counts[stem] = counts.get(stem, 0) + 1
    for tok, tf in counts.items():
        h = hashlib.md5(tok.encode("utf-8")).digest()
        idx = int.from_bytes(h[:4], "big") % DIM
        sign = 1.0 if (h[4] & 1) == 0 else -1.0
        vec[idx] += sign * (1.0 + math.log(tf))
    norm = math.sqrt(sum(v * v for v in vec)) or 1.0
    return [v / norm for v in vec]


def cosine(a: list[float], b: list[float]) -> float:
    return sum(x * y for x, y in zip(a, b))


def _slug(text: str) -> str:
    s = re.sub(r"[^a-z0-9]+", "-", text.lower()).strip("-")
    return s or "section"


def load_chunks(policy_dir: Path = POLICY_DIR) -> list[dict]:
    chunks: list[dict] = []
    for path in sorted(policy_dir.glob("*.md")):
        raw = path.read_text(encoding="utf-8")
        # Split on H2 headings; keep the text before the first H2 as its own section.
        parts = re.split(r"(?m)^##\s+", raw)
        intro = parts[0]
        intro_lines = [ln.strip() for ln in intro.splitlines() if ln.strip()]
        intro_title = intro_lines[0].lstrip("# ").strip() if intro_lines else path.stem
        intro_body = "\n".join(intro_lines[1:]).strip() if len(intro_lines) > 1 else ""
        if intro_body:
            chunks.append({
                "source": f"{path.name}#{_slug(intro_title)}",
                "file": path.name,
                "title": intro_title,
                "text": intro_body,
            })
        for part in parts[1:]:
            lines = [ln.strip() for ln in part.splitlines() if ln.strip()]
            if not lines:
                continue
            title = lines[0].strip()
            body = "\n".join(lines[1:]).strip()
            if not body:
                continue
            chunks.append({
                "source": f"{path.name}#{_slug(title)}",
                "file": path.name,
                "title": title,
                "text": body,
            })
    for c in chunks:
        c["vector"] = embed(c["title"] + " " + c["text"])
    return chunks


class PolicyStore:
    def __init__(self, policy_dir: Path = POLICY_DIR) -> None:
        self.chunks = load_chunks(policy_dir)

    def search(self, query: str, k: int = 3) -> list[dict]:
        qv = embed(query)
        scored = []
        for c in self.chunks:
            score = cosine(qv, c["vector"])
            scored.append({
                "source": c["source"],
                "title": c["title"],
                "text": c["text"],
                "score": round(score, 4),
            })
        scored.sort(key=lambda x: x["score"], reverse=True)
        return scored[:k]

    def extract_answer(self, query: str, results: list[dict], min_score: float = 0.10) -> tuple[str, list[str]]:
        """Return (answer, sources) using top matching sentences when no LLM is set."""
        good = [r for r in results if r["score"] >= min_score]
        if not good:
            return "", []
        top = good[0]
        q_tokens = {stem_token(t) for t in tokenize(query, for_query=True)}
        if not q_tokens:
            # e.g. only generic words ("what is the policy?") -> use full tokenizer
            q_tokens = {stem_token(t) for t in tokenize(query)}
        # Split the top section (and any close runner-up) into candidate sentences.
        candidates: list[tuple[float, str, str]] = []
        for rank, res in enumerate(good):
            if rank > 0 and res["score"] < top["score"] * 0.78:
                continue
            sentences = re.split(r"(?<=[.!?])\s+|\n+", res["text"])
            for sent in sentences:
                sent = sent.replace("**", "").replace("`", "").strip(" -*\t")
                if len(sent) < 15:
                    continue
                s_tokens = {stem_token(t) for t in tokenize(sent)}
                overlap = len(q_tokens & s_tokens)
                if overlap == 0:
                    continue
                score = (overlap
                         + max(0.0, res["score"]) * 4.0
                         + (0.35 if rank == 0 else 0.0)
                         + (0.15 if re.search(r"\d", sent) else 0.0))
                candidates.append((score, sent, res["source"]))
        candidates.sort(key=lambda x: x[0], reverse=True)
        if not candidates:
            return "", []
        # Require the best sentence to cover enough of the meaningful query words
        best_overlap_set = {stem_token(t) for t in tokenize(candidates[0][1])}
        needed = len(q_tokens & best_overlap_set)
        if needed == 0:
            return "", []
        chosen: list[str] = []
        used_sources: list[str] = []
        for _, sent, src in candidates:
            if sent in chosen:
                continue
            chosen.append(sent)
            if src not in used_sources:
                used_sources.append(src)
            if len(chosen) >= 1:
                break
        answer = " ".join(chosen)
        answer += " (Source: " + ", ".join(used_sources[:2]) + ")"
        return answer, used_sources[:2]


_STORE: PolicyStore | None = None


def get_store() -> PolicyStore:
    global _STORE
    if _STORE is None:
        _STORE = PolicyStore()
    return _STORE
