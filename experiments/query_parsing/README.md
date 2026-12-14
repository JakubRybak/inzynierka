# Query Parsing Engine

A comprehensive module for semantic extraction of intent, categories, catalog features (closed and open), and residual concepts from search queries for a fashion e-commerce platform.

---

## Table of contents

1. [Feature overview](#feature-overview)
2. [Module structure (Where things are)](#module-structure-where-things-are)
3. [Available pipeline configurations](#available-pipeline-configurations)
4. [Available scripts and CLI](#available-scripts-and-cli)
   - [1. Query parsing (parser.py)](#1-parsing-individual-queries-parserpy)
   - [2. Benchmark runner (benchmark/run.py)](#2-running-the-benchmark-benchmarkrunpy)
   - [3. Query sampling (benchmark/dataset.py)](#3-sampling-the-test-dataset-benchmarkdatasetpy)
   - [4. Unit tests](#4-running-unit-tests)
5. [Using the Python library (API)](#using-the-python-library-api)
6. [Benchmark results](#benchmark-results)
7. [Environment variables and requirements](#environment-variables-and-requirements)

---

## Feature overview

The module transforms a raw user query (e.g. *"czarna dopasowana sukienka na wesele do 250 zł"*, *"men's white cotton tee without elastane"*) into a structured search filter object:

- **Full coverage of 22 fashion categories** and detection of queries outside the catalog (`category: null`).
- **Closed feature extraction**: colors, patterns, length, fit, neckline, material composition, closure type, insulation, etc. (according to the catalog's strict vocabulary of allowed values).
- **Open feature extraction**:
  - `brand`: brand name (`in`).
  - `price`: numeric price with a precise relation (`around`, `lte`, `gte`, `lt`, `gt`).
- **Residual concepts (`residual`)**: words and phrases outside the fixed database schema (style, occasion, specific details, e.g. *"na wesele"*, *"for gym"*, *"oversized"*, *"vintage"*), passed to the vector ranker / semantic search.
- **Multilingual support**: recognition of queries in Polish, English, and Spanish, with typo tolerance.

---

## Module structure (Where things are)

```
experiments/query_parsing/
├── README.md                  # This documentation
├── __init__.py                # Public API exports (parse_query, QueryParser, CONFIGS)
├── parser.py                  # Main configuration registry, result assembler, QueryParser class, and CLI
│
├── core/                      # Domain core, schemas, and prompt logic
│   ├── catalog.py             # Definitions of 22 categories, features, values, validation rules, and JSON schemas
│   ├── few_shots.py           # Example sets: 15 for categorization + 5 per category (110 in total)
│   └── prompts_loader.py      # Loader for modular YAML files with caching
│
├── clients/                   # External model clients with retries and connection pooling
│   ├── jev.py                 # Jev 1.14 client (TypeSafe System One API with zstd) for categorization and closed features
│   └── llm.py                 # Cerebras client (Qwen 3.8 27B, GPT-OSS-120B) and Vertex AI (Gemini 3.5 Flash-Lite)
│
├── prompts/                   # Modular prompt definitions in YAML format
│   ├── category_classification.yaml # Stage 1 instructions and criteria (category classification in Jev)
│   ├── closed_features.yaml         # Questions and selection criteria for closed features in Jev (split architecture)
│   ├── feature_definitions.yaml     # Rules for shared features and residual handling
│   ├── full_extraction.yaml         # Full extraction prompt template for the two-stage pipeline (LLM)
│   ├── open_extraction.yaml         # Open feature extraction prompt template (brand, price, residual)
│   └── categories/                  # 22 YAML files with category-specific rules
│       ├── dresses.yaml
│       ├── t-shirts.yaml
│       ├── jeans.yaml
│       └── ...
│
├── benchmark/                 # Testing and evaluation environment
│   ├── run.py                 # Main benchmark runner with incremental JSON saving (checkpoint)
│   ├── dataset.py             # Loading and stratified sampling of the test dataset
│   ├── evaluate.py            # Metric calculation: F1, Precision, Recall, Exact Match, latency percentiles, costs
│   ├── queries/               # Dataset of 1535 test queries split into thematic folders
│   └── results/               # Benchmark result JSON files (e.g. benchmark_100_seed42.json)
│
└── tests/                     # Offline unit tests
    ├── test_query_parsing.py    # Offline parser, schema, validation, and leakage tests
    ├── test_query_schema.py     # Validation of label values in benchmark queries
    ├── test_dataset_exclusions.py # Dataset identity, exclusions, and sampling
    └── test_single_extraction.py # Single-stage extraction and schemas
```

---

The catalog in `core/catalog.py` reads shared feature contracts from
`feature_extraction/schema/` and model-facing feature definitions from
`feature_extraction/llm/prompts/`. Changes to these production resources affect
this experiment. Its parser, clients, and query prompts are stored locally in
`experiments/query_parsing/`.

## Available pipeline configurations

All configurations are defined in the `CONFIGS` dictionary in [`parser.py`](parser.py):

| Configuration key | Architecture | LLM model / Provider | Pipeline stages |
| :--- | :---: | :--- | :--- |
| **`full_qwen`** *(default)* | **2-step (Full)** | **Qwen 3.8 27B** (Cerebras, `reasoning: none`) | Jev 1.14 (Category) → Qwen 3.8 27B (Full extraction) |
| **`full_gpt_oss`** | **2-step (Full)** | **GPT-OSS-120B** (Cerebras, `reasoning: low`) | Jev 1.14 (Category) → GPT-OSS-120B (Full extraction) |
| **`full_gemini`** | **2-step (Full)** | **Gemini 3.5 Flash-Lite** (Vertex AI) | Jev 1.14 (Category) → Gemini 3.5 Flash-Lite |
| **`split_qwen`** | **3-step (Split)** | **Qwen 3.8 27B** (Cerebras, `reasoning: none`) | Jev (Category) → Jev (Closed features) → Qwen (Brand/Price/Residual) |
| **`split_gpt_oss`** | **3-step (Split)** | **GPT-OSS-120B** (Cerebras, `reasoning: low`) | Jev (Category) → Jev (Closed features) → GPT-OSS (Brand/Price/Residual) |
| `single_qwen` | 1-step | Qwen 3.8 27B | Category, filters, and residual in one call |
| `single_gpt_oss` | 1-step | GPT-OSS-120B | Category, filters, and residual in one call |

Both single-stage variants use the same classification instructions, extraction rules, and feature definitions for all 22 categories.

---

## Available scripts and CLI

### 1. Parsing individual queries (`parser.py`)

Quickly test query parsing directly from the command line:

```bash
# Basic parsing (uses the default full_qwen configuration)
.venv/bin/python -m experiments.query_parsing.parser "czarna skórzana kurtka z zamkiem do 300 zł"

# Parse with another configuration (e.g. full_gemini or split_qwen)
.venv/bin/python -m experiments.query_parsing.parser "orange trench coat with hood" --config full_gemini

# Display full JSON with timing and cost metadata
.venv/bin/python -m experiments.query_parsing.parser "damska koszula w paski zara" --json
```

**Available options:**

- `query`: Text query to parse.
- `--config`: Pipeline selection (`full_qwen`, `full_gpt_oss`, `full_gemini`, `split_qwen`, `split_gpt_oss`, `single_qwen`, `single_gpt_oss`). Default: `full_qwen`.
- `--json`: Pure JSON output (includes predictions, stage timings, and cost).

---

## 2. Running the benchmark (`benchmark/run.py`)

Run batch model evaluation on a selected test dataset:

```bash
# Quick benchmark for N=30 queries (all 7 configurations)
.venv/bin/python -m experiments.query_parsing.benchmark.run --size 30

# Larger benchmark for N=250 queries with stratified sampling
.venv/bin/python -m experiments.query_parsing.benchmark.run --size 250 --seed 42

# Benchmark only the selected configuration (e.g. full_qwen)
.venv/bin/python -m experiments.query_parsing.benchmark.run --configs full_qwen --size 100

# Full benchmark on the entire available dataset (1535 queries)
.venv/bin/python -m experiments.query_parsing.benchmark.run --all-queries

# Restrict the benchmark to selected categories
.venv/bin/python -m experiments.query_parsing.benchmark.run --category Dresses --category Shirts --size 50
```

**Available options:**

- `--configs`: Configurations to run (e.g. `full_qwen`, `split_qwen`, or `all`). Default: `all`.
- `--size`: Sample size (integer) or `all`. Selects a stratified sample across all 22 categories. Default: `30`.
- `--all-queries`: Equivalent to `--size all` (runs all 1535 queries).
- `--seed`: Random seed for reproducible sampling. Default: `42`.
- `--category`: Restrict the benchmark to a specific category (the flag can be repeated).
- `--budget-usd`: Jev API budget limit in USD (automatically scaled by sample size by default).
- `--output`: Custom path to the output JSON file. Default: `experiments/query_parsing/benchmark/results/benchmark_<size>_seed<seed>.json`.
- `--fresh`: Force query processing from scratch (ignores the existing checkpoint).

> [!TIP]
> The benchmark runner saves its state to a JSON file after **every single query**. If the process is interrupted (e.g. with `Ctrl+C`), running it again with the same path resumes exactly where it stopped!

---

### 3. Sampling the test dataset (`benchmark/dataset.py`)

A utility for inspecting and exporting test query samples:

```bash
# Generate a random sample of 50 queries as a CSV file
.venv/bin/python -m experiments.query_parsing.benchmark.dataset --size 50 --seed 42 > sample_50.csv
```

**Available options:**

- `--size`: Number of queries or `all`.
- `--seed`: Random seed (default: `42`).
- `--category`: Restrict to a selected category.

- `--exclude`: File or directory of queries to exclude; the option can be repeated. Supports CSV, JSON, JSONL, benchmark results with a `queries` field, CSV directories, and TXT with one `query_id` per line.

Example of sampling 100 queries without duplicates from an earlier benchmark:

```bash
.venv/bin/python -m experiments.query_parsing.benchmark.dataset \
  --size 100 --seed 42 \
  --exclude experiments/query_parsing/benchmark/results/benchmark_50_seed42.json \
  > sample_100.csv
```

The export includes `query_id`: the SHA-256 of the text after Unicode NFC normalization, case normalization, and whitespace normalization. When the exclusion file contains `query` text, the ID is calculated from it; a `query_id` field alone or a list of IDs in JSON/TXT is also sufficient. Exclusions are applied before sampling and allocation of sample slots across categories. This mode also removes duplicates from the candidate pool. Counts of excluded and remaining queries are written to stderr, while stdout contains only CSV. An insufficient pool after exclusions causes an error.

The `load_dataset_rows(..., exclude=[Path(...)])` API supports the same exclusions. The benchmark runner can read the exported CSV file as a custom dataset. Exclusion does not detect paraphrases or guarantee independence from examples previously used to refine the parser. Sampling still uses the existing pool; it does not generate new content.


---

### 4. Running unit tests

All tests in `experiments/query_parsing/tests/` are offline tests — they run quickly without connecting to paid APIs:

```bash
.venv/bin/python -m unittest discover -s experiments/query_parsing/tests -v
```

Tests cover, among other things:

- Coverage of all 22 categories and integrity of catalog criteria.
- Validity of JSON schemas for Vertex AI and Cerebras.
- Zero data leakage between the 110 few-shot examples and the benchmark query dataset.
- Correct mapping of rules and operators, and response validator behavior.
- Offline parser behavior using mocks.

---

## Using the Python library (API)

### Simple function call (`parse_query`)

The simplest way to parse a query in an application:

```python
from experiments.query_parsing import parse_query

# Basic parsing (full_qwen by default)
result = parse_query("czarna sukienka na wesele do 200 zł")

print(result)
# {
#   "category": "Dresses",
#   "filters": [
#     {"feature": "colors", "operator": "equals_set", "values": ["Black"]},
#     {"feature": "price", "operator": "lte", "value": 200.0}
#   ],
#   "residual": ["na wesele"]
# }

# Parse with timing and cost metadata included
result_with_meta = parse_query("polo big and tall", config="full_qwen", include_meta=True)
print(result_with_meta["_meta"]["total_latency_seconds"])  # e.g. 0.684
print(result_with_meta["_meta"]["total_cost_usd"])        # e.g. 0.0017
```

### Advanced: `QueryParser` class (Thread-safe singleton)

For web services, FastAPI/Flask microservices, and workers, use a `QueryParser` instance, which maintains an HTTP connection pool and authentication sessions:

```python
from experiments.query_parsing import QueryParser

# Initialize the parser (loads the catalog and prepares clients)
parser = QueryParser()

# Optional network connection warmup at application startup
warmup_times = parser.warmup(["full_qwen"])
print("Connections warmed up:", warmup_times)

# Efficient query parsing in the request handling loop
res = parser.parse("white silk blouse with long sleeves", config="full_qwen")
```

---

## Benchmark results

[`benchmark_50_seed42.json`](benchmark/results/benchmark_50_seed42.json) contains results for all seven configurations on 50 queries (seed 42).
Results from earlier runs with 5, 30, 100, and 250 queries are in Git history.

Compare variants on the same sample:

```sh
.venv/bin/python -m experiments.query_parsing.benchmark.run --size 50 --seed 42 --configs all
```

---

## Environment variables and requirements

The project root should contain a `.env` file with API provider keys:

```env
# TypeSafe API key (for Jev 1.14: categorization and closed features)
TYPESAFE_API_KEY=...

# Cerebras API key (for Qwen 3.8 27B and GPT-OSS-120B)
CEREBRAS_API_KEY=csk-...

# Optional for Vertex AI (Gemini 3.5 Flash-Lite):
GOOGLE_CLOUD_PROJECT=project-3a86f100-1aae-4780-84b
GOOGLE_CLOUD_LOCATION=global
```

Using Vertex AI requires active Google Cloud Application Default Credentials (`gcloud auth application-default login`).
