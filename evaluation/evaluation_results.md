# Evaluation Results

## Aggregate Metrics

Placeholder summary — re-run `python evaluation/evaluate_ragas.py` after indexing corpus documents and setting `GOOGLE_API_KEY`.

| Metric | Target |
|---|---|
| Recall@K | Reported in `evaluation_summary.json` |
| Precision@K | Reported in `evaluation_summary.json` |
| Faithfulness | From Verifier node |
| Answer relevance | Token-overlap heuristic vs ground truth |
| Citation correctness | Citations mapped to retrieved docs |

## How to regenerate

```bash
# From repo root, with .env containing GOOGLE_API_KEY
python evaluation/evaluate_ragas.py
```

See also: `evaluation/evaluation_results.json` and `evaluation/evaluation_summary.json`.
