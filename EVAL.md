# Search evaluation

Accepted baseline, measured on 2026-12-31.

The evaluation checks whether search finds the right note or memory. It calls
no LLM, so it measures retrieval only, not the quality of an agent's answers.

## Setup

| Item                 | Value                                                         |
| -------------------- | ------------------------------------------------------------- |
| Code                 | last commit                                                   |
| Embeddings           | Local `paraphrase-multilingual-MiniLM-L12-v2`, 384 dimensions |
| Similarity threshold | 0.25                                                          |
| Notes indexed        | 81                                                            |
| Questions            | 50: 36 about notes, 8 about memories, 6 with no answer        |
| Results per search   | Up to 5                                                       |

Run it from the repository root:

```bash
python -m evals.retrieval
```

The questions are some my personal, so they stay outside the repository, in
`~/.mnemosyne/evals/questions.yaml`. This report refers to them by number and
leaves out their text and the titles of the notes found.

You can try out your own  questions + Obsidan-Vault if you were to clone this repo.

## Results

- **First:** the right result was in first place.
- **Top 5:** the right result was among the results returned.
- **MRR:** the average of 1/position, counting 0 when it was not found.

| Search | First | Top 5 | MRR | Questions |
|---|---|---|---|---|
| Notes, all | 78% | 100% | 0.87 | 36 |
| Notes, English | 90% | 100% | 0.94 | 21 |
| Notes, Spanish | 60% | 100% | 0.77 | 15 |
| Memories | 88% | 88% | 0.88 | 8 |

## Similarity threshold

"Noise" counts the 6 questions with no answer that still returned notes.

| Threshold | First | Top 5 | MRR | Noise |
|---|---|---|---|---|
| Keywords only | 72% | 86% | 0.78 | 5/6 |
| 0.15 | 78% | 100% | 0.87 | 6/6 |
| **0.25 (current)** | **78%** | **100%** | **0.87** | **6/6** |
| 0.35 | 81% | 100% | 0.89 | 6/6 |
| 0.45 | 81% | 97% | 0.88 | 5/6 |
| 0.55 | 78% | 94% | 0.84 | 5/6 |

Moving from 0.25 to 0.35 gains one question in first place. That is too small
a difference, on 36 questions, to justify a change.

## Questions not in first place

| Question | Language | Searched | Position |
|---|---|---|---|
| 5 | Spanish | Notes | 3 |
| 10 | English | Notes | 3 |
| 13 | Spanish | Notes | 2 |
| 15 | English | Notes | 2 |
| 18 | Spanish | Notes | 3 |
| 21 | Spanish | Notes | 2 |
| 27 | Spanish | Notes | 3 |
| 31 | Spanish | Notes | 2 |
| 46 | Spanish | Memories | Not found |

## Findings

- **Search finds the right note, but does not always rank it first.** All 36
  note questions have it in the top 5, and 28 have it in first place.
- **Spanish ranks worse than English.** Six of the eight note misses are Spanish
  questions. The cause has not been investigated.
- **Questions with no answer still return notes.** Keyword search alone does
  this for 5 of the 6, so raising the similarity threshold cannot fix it.
- **An old plan can outrank the current system.** In question 10, a project's
  original proposal ranks above the note that describes what was built.
- **Question 46 may be misclassified.** It asks about a project, so its answer
  may belong in a note instead of a memory.

## Corrections to the questions

The first complete run scored 69% first and 97% top 5 on 32 note questions,
because four questions named notes that did not exist. The search code did not
change between runs. Only the questions did:

| Change | Questions | First | Top 5 |
|---|---|---|---|
| First run | 32 | 69% | 97% |
| Fixed the note titles in questions 8, 10, 22 and 23 | 36 | 69% | 97% |
| Corrected the expected notes in 24 to 27, and reworded 27 | 36 | 78% | 100% |

Questions 24 to 27 were corrected after reading the notes: another note about
the same project also had the answer, or was the only one that had it.

## Limits

- The set is small: one note question is worth about 3 points, and one memory
  question about 13.
- Some expected answers were corrected after seeing the results, so compare
  future runs with this baseline only if they use the same questions.
- Results also change when the notes in the vault change.

## Next steps

1. Find out whether keyword or vector search causes the six Spanish misses.
2. Decide how search should behave when there is no good answer.
3. Review question 46.
