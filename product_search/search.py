"""One search from the terminal, with the real parser, embeddings and Jev (paid, about $0.003).

    python product_search/search.py "black midi dress for a wedding"
    python product_search/search.py "red bomber jacket" --ranking hybrid
"""
import argparse
import html

from engine import DEFAULT_RANKING, RANKINGS, load_engine

SHOWN = 10


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("query")
    ap.add_argument("--ranking", choices=RANKINGS, default=DEFAULT_RANKING)
    args = ap.parse_args()
    engine = load_engine()
    out = engine.search(args.query, args.ranking)
    if "error" in out:
        raise SystemExit(f"{out['error']['stage']} failed: {out['error']['message']}")
    print(f"Filters: {out.get('condition', out.get('message'))}")
    print(f"Other phrases: {', '.join(out['parsed']['residual']) or 'none'}")
    print(f"Products: {out['counts']['candidates']} of {out['counts']['index']}")
    for warning in out["warnings"]:
        print(f"Warning: {warning}")
    for n, r in enumerate(out["results"][:SHOWN], 1):
        p = engine.products[engine.position[r["id"]]]
        grade = f"  Jev {r['rerank']['grade']:.2f}" if r["rerank"] else ""
        print(f"{n:3d}. {r['score']:6.2f}{grade}  {html.unescape(p['name'])}, {html.unescape(p['brand'])}  [{r['id']}]")
    print("Times: " + ", ".join(f"{k.removesuffix('_ms')} {v:.0f} ms" for k, v in out["timings"].items() if k.endswith("_ms")))


if __name__ == "__main__":
    main()
