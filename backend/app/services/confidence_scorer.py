"""Module M2 – Confidence scorer – owner: Muhammad Hammad – implements FR-RQ-02 (SRDS 5.6.3)

confidence(r) = number of interpretations that contain a requirement with the same meaning as r,
divided by the number of interpretations. "Same meaning" = cosine similarity of the two text
embeddings is at or above a threshold (setting SIMILARITY_THRESHOLD), and both texts have the same numbers.
"""
from __future__ import annotations

import math
import re
from collections.abc import Callable, Sequence

from app.schemas.messages import MatchScore, RequirementItem, ReExtractedItem, ScoredRequirement, Variant

Item = RequirementItem | ReExtractedItem


def cosine(a: Sequence[float], b: Sequence[float]) -> float:
    dot = sum(x * y for x, y in zip(a, b))
    norm = math.sqrt(sum(x * x for x in a)) * math.sqrt(sum(y * y for y in b))
    return dot / norm if norm else 0.0


def same_numbers(r1: str, r2: str) -> bool:
    """Embeddings hardly see the difference between "24 hours" and "2 hours", so numbers are compared separately."""
    return set(re.findall(r"\b\d+", r1)) == set(re.findall(r"\b\d+", r2))


class ConfidenceScorer:
    def __init__(self, embed: Callable[[list[str]], list[list[float]]], similarity_threshold: float) -> None:
        self._embed = embed
        self.similarity_threshold = similarity_threshold
        self._vectors: dict[str, list[float]] = {}

    # ------------------------------------------------ same_meaning
    def _load(self, texts: list[str]) -> None:
        """Embed all new texts in one call (cheaper than one call per pair)."""
        new = [t for t in dict.fromkeys(texts) if t not in self._vectors]
        if new:
            self._vectors.update(zip(new, self._embed(new), strict=True))

    def similarity(self, r1: str, r2: str) -> float:
        if r1.strip().lower() == r2.strip().lower():
            return 1.0
        self._load([r1, r2])
        return cosine(self._vectors[r1], self._vectors[r2])

    def same_meaning(self, r1: str, r2: str) -> bool:
        return self.similarity(r1, r2) >= self.similarity_threshold and same_numbers(r1, r2)

    # ------------------------------------------------ score
    def score(
        self, reference: list[ScoredRequirement], interps: list[list[Item]], by_code: bool = False
    ) -> tuple[list[ScoredRequirement], list[list[MatchScore]]]:
        """Return the reference with confidence and variants, and the match scores per interpretation.

        by_code=False: a requirement may match any item of an interpretation (first extraction).
        by_code=True: it is compared with the item that has the same code (re-extraction).
        """
        self._load([r.text for r in reference] + [i.text for interp in interps for i in interp])
        all_scores: list[list[MatchScore]] = []
        votes: dict[str, list[str | None]] = {r.code: [] for r in reference}  # disagreeing text, None = omitted
        for interp in interps:
            pairs = self._compare_by_code(reference, interp) if by_code else self._compare(reference, interp)
            row = [score for score, _ in pairs]
            for score, variant in pairs:
                if not score.match:
                    votes[score.code].append(variant)
            all_scores.append(row)

        scored = []
        for r in reference:
            matches = len(interps) - len(votes[r.code])
            others = [v for v in votes[r.code] if v is not None]
            scored.append(
                r.model_copy(
                    update={
                        "confidence": matches / len(interps) if interps else 0.0,
                        "variants": self._variants(r, matches, others),
                        "omitted": len(votes[r.code]) - len(others),
                    }
                )
            )
        return scored, all_scores

    def _compare(self, reference: list[ScoredRequirement], interp: list[Item]) -> list[tuple[MatchScore, str | None]]:
        """Match scores of one interpretation, each with the disagreeing variant (None = omitted)."""
        scores = []
        for r in reference:
            match, best, text = max((self.same_meaning(r.text, i.text), self.similarity(r.text, i.text), i.text) for i in interp)
            scores.append(
                MatchScore(
                    code=r.code,
                    text=r.text,
                    best_text=text,
                    similarity=round(best, 3),
                    match=match,
                )
            )
        # Items that match nothing are other readings of the requirements that found no match.
        open_refs = [r for r, s in zip(reference, scores) if not s.match]
        variants: dict[str, tuple[float, str]] = {}
        for item in interp:
            if any(self.same_meaning(r.text, item.text) for r in reference):
                continue
            related = [(self.similarity(r.text, item.text), r.code) for r in open_refs if r.category == item.category]
            sim, code = max(related, default=(0.0, ""))
            if sim >= self.similarity_threshold / 2 and sim > variants.get(code, (0.0, ""))[0]:
                variants[code] = (sim, item.text)
        return [(s, variants[s.code][1] if s.code in variants else None) for s in scores]

    def _compare_by_code(
        self, reference: list[ScoredRequirement], interp: list[Item]
    ) -> list[tuple[MatchScore, str | None]]:
        items = {i.code: i for i in interp}
        pairs = []
        for r in reference:
            item = items.get(r.code)
            if item is None or not item.needed:
                agree = item is not None and not r.needed
                pairs.append((MatchScore(code=r.code, text=r.text, best_text=None, similarity=float(agree), match=agree), None))
                continue
            sim = self.similarity(r.text, item.text) if r.needed else 0.0
            match = r.needed and self.same_meaning(r.text, item.text)
            pairs.append(
                (MatchScore(code=r.code, text=r.text, best_text=item.text, similarity=round(sim, 3), match=match), item.text)
            )
        return pairs

    def _variants(self, r: ScoredRequirement, matches: int, others: list[str]) -> list[Variant]:
        """Group equal-meaning wordings. The reference wording comes first when votes are equal."""
        groups = [Variant(text=r.text, votes=matches)] if r.needed else []
        for text in others:
            group = next((g for g in groups if self.same_meaning(g.text, text)), None)
            if group is None:
                groups.append(Variant(text=text, votes=1))
            else:
                group.votes += 1
        return sorted(groups, key=lambda g: g.votes, reverse=True)
