from collections.abc import Hashable
from uuid import UUID

from app.domain.models.search import SearchHit

RRF_K = 60


def fused_scores[Key: Hashable](rankings: list[list[Key]]) -> dict[Key, float]:
    scores: dict[Key, float] = {}
    for ranking in rankings:
        for position, key in enumerate(ranking, start=1):
            scores[key] = scores.get(key, 0.0) + 1 / (RRF_K + position)
    return scores


def reciprocal_rank_fusion(
    rankings: list[list[SearchHit]], limit: int
) -> list[SearchHit]:
    hits: dict[UUID, SearchHit] = {
        hit.memory.id: hit for ranking in rankings for hit in ranking
    }
    scores = fused_scores([[hit.memory.id for hit in ranking] for ranking in rankings])
    ordered = sorted(
        scores,
        key=lambda memory_id: (scores[memory_id], hits[memory_id].memory.created_at),
        reverse=True,
    )
    return [
        SearchHit(memory=hits[memory_id].memory, score=scores[memory_id])
        for memory_id in ordered[:limit]
    ]
