"""Module M2 – confidence scorer tests – owner: Muhammad Hammad – FR-RQ-02, SRDS 5.6.3"""
import pytest

from app.schemas.messages import RequirementItem, ReExtractedItem, ScoredRequirement
from app.services.confidence_scorer import ConfidenceScorer, cosine

# Hand-made vectors: A and A2 mean the same, B is another reading of A, C is something else.
VECTORS = {"A": [1, 0, 0], "A2": [0.9, 0.436, 0], "B": [0.6, 0.8, 0], "B2": [0.6, 0.79, 0.1], "C": [0, 0, 1]}


def scorer(threshold=0.8):
    calls = []

    def embed(texts):
        calls.append(texts)
        return [VECTORS[t] for t in texts]

    s = ConfidenceScorer(embed, threshold)
    s.calls = calls
    return s


def ref(code, text, category="rule", needed=True):
    return ScoredRequirement(code=code, text=text, category=category, confidence=0, needed=needed)


def item(text, category="rule"):
    return RequirementItem.model_construct(text=text, category=category)


def test_cosine():
    assert cosine([1, 0], [1, 0]) == 1 and cosine([1, 0], [0, 1]) == 0 and cosine([0, 0], [1, 1]) == 0


def test_same_meaning_uses_the_threshold():
    assert scorer().same_meaning("A", "A2") is True
    assert scorer().same_meaning("A", "B") is False
    assert scorer(threshold=0.5).same_meaning("A", "B") is True
    assert scorer().same_meaning("Any Text", "any text ") is True  # equal text needs no embedding


def test_different_numbers_are_never_the_same_meaning():
    """Real embeddings give such sentences a similarity of about 0.97."""
    texts = ["Cancel up to 24 hours before.", "Cancel up to 2 hours before."]
    s = ConfidenceScorer(lambda new: [[1, 0] for _ in new], 0.8)
    assert s.similarity(*texts) == 1 and s.same_meaning(*texts) is False
    [r], [[score]] = s.score([ref("R1", texts[0])], [[item(texts[1])]])
    assert r.confidence == 0 and (score.similarity, score.match) == (1, False)
    assert [v.text for v in r.variants] == [texts[1], texts[0]]  # both readings become options of the question


@pytest.mark.parametrize("matching, expected", [(5, 1.0), (3, 0.6), (2, 0.4), (0, 0.0)])
def test_confidence_is_the_fraction_of_interpretations_with_a_match(matching, expected):
    interps = [[item("A2")]] * matching + [[item("B")]] * (5 - matching)
    [r], scores = scorer().score([ref("R1", "A")], interps)
    assert r.confidence == expected
    assert [row[0].match for row in scores] == [True] * matching + [False] * (5 - matching)


def test_scores_explain_the_match():
    _, [[s]] = scorer().score([ref("R1", "A")], [[item("C"), item("A2")]])
    assert (s.code, s.best_text, s.similarity, s.match) == ("R1", "A2", 0.9, True)


def test_variants_group_votes_and_count_omissions():
    interps = [[item("A")], [item("B")], [item("B2")], [item("B")], [item("C")]]
    [r], _ = scorer().score([ref("R1", "A")], interps)
    assert [(v.text, v.votes) for v in r.variants] == [("B", 3), ("A", 1)]
    assert r.omitted == 1  # C is not another reading of A


def test_variant_is_not_taken_from_another_matched_requirement_or_category():
    refs = [ref("R1", "A"), ref("R2", "B")]
    [r1, _], _ = scorer().score(refs, [[item("B")]])  # B belongs to R2
    assert r1.omitted == 1 and [v.text for v in r1.variants] == ["A"]
    [r1], _ = scorer().score([ref("R1", "A")], [[item("B", category="data")]])
    assert r1.omitted == 1


def test_reference_text_wins_a_tie():
    [r], _ = scorer().score([ref("R1", "A")], [[item("B")], [item("A")]])
    assert [v.text for v in r.variants] == ["A", "B"]


def test_all_texts_are_embedded_in_one_call():
    s = scorer()
    s.score([ref("R1", "A")], [[item("B")], [item("A2")], [item("B")]])
    assert len(s.calls) == 1 and sorted(s.calls[0]) == ["A", "A2", "B"]


def test_by_code_compares_only_the_same_requirement():
    def re_item(code, text, needed=True):
        return ReExtractedItem.model_construct(code=code, text=text, category="rule", needed=needed)

    refs = [ref("R1", "A"), ref("R2", "C", needed=False)]
    interps = [[re_item("R1", "B"), re_item("R2", "A", needed=False)], [re_item("R1", "A2"), re_item("R2", "C")]]
    [r1, r2], _ = scorer().score(refs, interps, by_code=True)
    assert r1.confidence == 0.5  # "A" under R2 does not count for R1
    assert r2.confidence == 0.5  # agreement about "not needed" counts as a match
