"""Compute the keyword baseline once, then prepare or run the selected LLM variants."""

from .keywords import run as rules
from .llm import run as llm


def main():
    args = llm.parse_args(__doc__)
    if args.keywords.resolve() == args.output.resolve():
        raise ValueError('Use separate directories for keyword and LLM results')
    rules.run(args.dataset, args.keywords)
    llm.run(args)


if __name__ == '__main__':
    main()
