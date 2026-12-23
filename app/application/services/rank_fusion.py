
from uuid import UUID

from app.domain.models.search import SearchHit

RRF_K = 60


def reciprocal_rank_fusion(rankings: list[list[SearchHit]], 
                           limit: int
                           ) -> list[SearchHit]:
    
    scores: dict[UUID, float] = {}
    hits: dict[UUID, SearchHit] = {}
    for ranking in rankings:
        for position, hit in enumerate(ranking, start=1):
            memory_id = hit.memory.id
            scores[memory_id] = scores.get(memory_id, 0.0) + 1 / (RRF_K + position)
            hits[memory_id] = hit
    ordered = sorted(
        scores,
        key=lambda memory_id: (scores[memory_id], hits[memory_id].memory.created_at),
        reverse=True,
    )
    return [
        SearchHit(memory=hits[memory_id].memory, score=scores[memory_id])
        for memory_id in ordered[:limit]
    ]
    