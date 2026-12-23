import argparse
import re
from pathlib import Path

import pandas as pd


TERMS = {
    'English': [
        'shirt', 'shirts', 't shirt', 't shirts', 'tshirt', 'tshirts', 'tee', 'tees',
        'polo', 'polos', 'tank top', 'tank tops', 'top', 'tops', 'blouse', 'blouses',
        'bodysuit', 'bodysuits', 'sweater', 'sweaters', 'cardigan', 'cardigans',
        'hoodie', 'hoodies', 'sweatshirt', 'sweatshirts', 'jacket', 'jackets',
        'coat', 'coats', 'parka', 'parkas', 'vest', 'vests', 'blazer', 'blazers',
        'pants', 'trousers', 'jeans', 'shorts', 'joggers', 'sweatpants',
        'dress', 'dresses', 'skirt', 'skirts', 'jumpsuit', 'jumpsuits', 'leggings'
    ],
    'Polish': [
        'koszulka', 'koszulki', 'koszulkę', 'koszulke', 'koszulek', 'koszula',
        'koszule', 'koszulę', 'koszul', 'bluzka', 'bluzki', 'bluzkę', 'bluzke',
        'bluza', 'bluzy', 'bluzę', 'bluze', 'bluz', 'sweter', 'swetry', 'swetra',
        'kardigan', 'kardigany', 'kurtka', 'kurtki', 'kurtkę', 'kurtke', 'kurtek',
        'płaszcz', 'płaszcze', 'plaszcz', 'plaszcze', 'trencz', 'trencze',
        'kamizelka', 'kamizelki', 'marynarka', 'marynarki', 'żakiet', 'zakiet',
        'spodnie', 'spodni', 'spodenki', 'szorty', 'dżinsy', 'dzinsy', 'jeansy',
        'joggery', 'dres', 'dresy', 'bojówki', 'bojowki', 'legginsy', 'getry',
        'sukienka', 'sukienki', 'sukienkę', 'sukienke', 'sukienek', 'suknia',
        'suknie', 'spódnica', 'spódnice', 'spodnica', 'spodnice', 'kombinezon',
        'kombinezony', 'bezrękawnik', 'bezrekawnik', 'podkoszulek', 'podkoszulki'
    ]
}


def match_keywords(queries):
    """Return matched clothing terms per query, grouped by keyword language."""
    normalized = queries.str.replace(r'[-‐‑–]+', ' ', regex=True).str.replace(r'\s+', ' ', regex=True)
    matches = {}
    for language, words in TERMS.items():
        alternatives = '|'.join(re.escape(w) for w in sorted(words, key=len, reverse=True))
        pattern = re.compile(rf'(?<!\w)(?:{alternatives})(?!\w)', re.IGNORECASE)
        matches[language] = normalized.str.findall(pattern)
    return matches


def main():
    parser = argparse.ArgumentParser(description="Export clothing queries from an Amazon ESCI Parquet file.")
    parser.add_argument("input", type=Path, help="Path to the source Parquet file")
    parser.add_argument("output", type=Path, help="Path to the output CSV file")
    args = parser.parse_args()

    if args.input.resolve() == args.output.resolve():
        parser.error("The input and output paths must be different.")

    data = pd.read_parquet(args.input, columns=["query_id", "query"])
    queries = data.drop_duplicates("query_id")["query"]
    matches = match_keywords(queries)
    candidates = (matches["English"] + matches["Polish"]).str.len().gt(0)
    args.output.parent.mkdir(parents=True, exist_ok=True)
    queries[candidates].drop_duplicates().to_csv(args.output, index=False)


if __name__ == "__main__":
    main()
