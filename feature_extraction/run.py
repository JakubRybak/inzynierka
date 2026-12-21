"""Run keyword extraction and prepare or execute missing-feature inference."""
import argparse
import json
import sys
from pathlib import Path

if __package__ in {None, ''}:
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from feature_extraction.pipeline import run
from feature_extraction.shared.settings import add_selection_arguments, load_settings, select_product_scope
from feature_extraction.schema import load_schemas


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--config', type=Path)
    add_selection_arguments(parser)
    parser.add_argument('--run-name', required=True)
    parser.add_argument('--stage', choices=['keywords', 'llm', 'all'], default='all')
    parser.add_argument('--limit', type=int)
    parser.add_argument('--mode', choices=['online', 'batch'], default='batch')
    parser.add_argument('--all-categories', action='store_true',
                        help='Use all supported categories; requires --all-products')
    parser.add_argument('--execute', action='store_true', help='Authorize paid LLM calls')
    parser.add_argument('--retry-missing', action='store_true',
                        help='Prepare or submit only confirmed unprocessed items from partial jobs')
    parser.add_argument('--allow-estimated-budget', action='store_true',
                        help='Allow a batch above the worst-case reservation if the forecast fits. Actual charges can exceed the budget.')
    args = parser.parse_args()
    if (args.retry_missing or args.allow_estimated_budget) and (args.mode != 'batch' or args.stage == 'keywords'):
        parser.error('Batch options require batch inference')
    if args.limit is not None and args.limit < 1:
        parser.error('--limit must be positive')
    if args.all_categories and not args.all_products:
        parser.error('--all-categories requires --all-products')
    settings = load_settings(args.config)
    select_product_scope(parser, args, settings)
    if args.mode == 'batch':
        settings['batch']['retry_missing'] = args.retry_missing
        settings['batch']['allow_estimated_budget'] = args.allow_estimated_budget
    if args.all_categories:
        schemas, _ = load_schemas()
        settings['categories'] = sorted({category for _, category in schemas})
    summary = run(settings, args.run_name, args.stage, args.execute, args.limit,
                  mode=args.mode)
    print(json.dumps(summary, indent=2))


if __name__ == '__main__':
    main()
