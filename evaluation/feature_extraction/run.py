"""Evaluate keyword extraction followed by Flash-Lite LOW/MEDIUM without references."""

from .keywords import run as rules
from .llm import run as llm
from .shared.common import load_dataset


def prepare(output, budget):
    rows = load_dataset()
    keywords = rules.keyword_results(rows)
    jobs, config = llm.prepare(output, budget, rows, keywords)
    rules.save(output, keywords)
    return rows, keywords, jobs, config


def main():
    args = llm.parse_args(__doc__)
    _, _, jobs, config = prepare(args.output, args.budget_usd)
    llm.run(args, jobs, config)


if __name__ == '__main__':
    main()
