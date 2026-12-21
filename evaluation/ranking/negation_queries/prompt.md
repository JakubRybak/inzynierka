Gemini 3.5 Flash-Lite wrote the queries in `queries.csv` on 29 November 2026, with temperature 0.7 and one call per category. Each call listed the 25 details of the category with the most products, among the details that at least 15 products of the category have and at least 15 lack (from `ranking/data/product_details.parquet`). A query was kept when its detail was on the list, its negated phrase was a part of it and no earlier query had the same text.

```text
You write realistic search queries for a fashion shop. Category: {category}.
These details occur on some products of the category (name: number of products):
{details}

Write 3 different queries, each asking for a product of this category WITHOUT exactly one of the listed details.
Each query names the garment and negates one detail, and asks for nothing else (no colour, size, brand or price).
Vary the wording of the negation (without, no, with no, not ...) and of the garment. Use only details from the list,
each at most once. Return JSON: a list of objects with "query", "negated_phrase" (the exact words of the query that
express the negation, e.g. "without pockets") and "detail" (the detail name from the list).
```
