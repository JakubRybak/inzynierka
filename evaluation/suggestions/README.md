# Evaluation of the suggestions

The suggestions of the search bar on the AmazonQAC test set: the prefix a shopper typed and the search they ended
with. The method and the results are described in
[search_ui/README_suggestions.md](../../search_ui/README_suggestions.md#evaluation); the tables are in
`results/report.md`.

```bash
python evaluation/suggestions/evaluate_suggestions.py   # downloads the test set to data/ on the first run
```
