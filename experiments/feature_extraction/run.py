"""Prepare keyword and LLM results, optionally executing paid requests."""
from .llm import run as llm


def main():
    llm.run(llm.parse_args(__doc__), extract_keywords=True)


if __name__ == '__main__':
    main()
