# Query Parsing Engine

Kompleksowy moduł semantycznej ekstrakcji intencji, kategorii, cech katalogowych (zamkniętych i otwartych) oraz pojęć residualnych z zapytań wyszukiwarkowych dla platformy e-commerce modowej.

---

## 📌 Spis treści
1. [Przegląd możliwości](#-przegląd-możliwości)
2. [Struktura modułu (Co gdzie jest)](#-struktura-modułu-co-gdzie-jest)
3. [Dostępne konfiguracje pipeline'u](#-dostępne-konfiguracje-pipelineu)
4. [Dostępne skrypty i CLI](#-dostępne-skrypty-i-cli)
   - [1. Parsowanie zapytań (parser.py)](#1-parsowanie-pojedynczych-zapytań-parserpy)
   - [2. Runner benchmarku (benchmark/run.py)](#2-uruchamianie-benchmarku-benchmarkrunpy)
   - [3. Próbkowanie zapytań (benchmark/dataset.py)](#3-próbkowanie-zbioru-testowego-benchmarkdatasetpy)
   - [4. Testy jednostkowe](#4-uruchamianie-testów-jednostkowych)
5. [Użycie jako biblioteka Python (API)](#-użycie-jako-biblioteka-python-api)
6. [Wyniki benchmarku](#wyniki-benchmarku)
7. [Zmienne środowiskowe i wymagania](#-zmienne-środowiskowe-i-wymagania)

---

## 🚀 Przegląd możliwości

Moduł przetwarza surowe zapytanie użytkownika (np. *"czarna dopasowana sukienka na wesele do 250 zł"*, *"men's white cotton tee without elastane"*) na ustrukturyzowany obiekt filtrów wyszukiwarki:

- **Pełne pokrycie 22 kategorii modowych** oraz detekcja zapytań spoza katalogu (`category: null`).
- **Ekstrakcja cech zamkniętych**: kolory, wzory, długość, fason, dekolt, skład materiałowy, rodzaj zapięcia, ocieplenie itp. (zgodnie z restrykcyjnym słownikiem dozwolonych wartości katalogu).
- **Ekstrakcja cech otwartych**:
  - `brand`: nazwa marki (`in`).
  - `price`: cena numeryczna z precyzyjną relacją (`around`, `lte`, `gte`, `lt`, `gt`).
- **Pojęcia residualne (`residual`)**: słowa i frazy wykraczające poza sztywny schemat bazy (styl, okazja, specyficzne detale, np. *"na wesele"*, *"for gym"*, *"oversized"*, *"vintage"*), przekazywane do rankera wektorowego / wyszukiwania semantycznego.
- **Wsparcie wielojęzyczne**: poprawne rozpoznawanie zapytań w języku polskim, angielskim, hiszpańskim oraz tolerancja na literówki.

---

## 📁 Struktura modułu (Co gdzie jest)

```
experiments/query_parsing/
├── README.md                  # Niniejsza dokumentacja
├── __init__.py                # Eksport publicznego API (parse_query, QueryParser, CONFIGS)
├── parser.py                  # Główny rejestr konfiguracji, assembler wyników, klasa QueryParser i CLI
│
├── core/                      # Rdzeń domeny, schematy i logika promptów
│   ├── catalog.py             # Definicje 22 kategorii, cech, wartości, reguł walidacji i schematów JSON
│   ├── few_shots.py           # Zbiory przykładów: 15 dla kategoryzacji + po 5 dla każdej kategorii (110 łącznie)
│   └── prompts_loader.py      # Moduł wczytujący modularne pliki YAML z cache'owaniem
│
├── clients/                   # Klienci zewnętrznych modeli z obsługą retry i connection poolingu
│   ├── jev.py                 # Klient Jev 1.14 (OpenRouter Decisions API) do kategoryzacji i cech zamkniętych
│   └── llm.py                 # Klient Cerebras (Qwen 3.8 27B, GPT-OSS-120B) oraz Vertex AI (Gemini 3.5 Flash-Lite)
│
├── prompts/                   # Modularne definicje promptów w formacie YAML
│   ├── category_classification.yaml # Instrukcje i kryteria etapu 1 (klasyfikacja kategorii w Jev)
│   ├── closed_features.yaml         # Pytania i kryteria wyboru cech zamkniętych w Jev (dla architektury split)
│   ├── feature_definitions.yaml     # Reguły cech wspólnych i specyfiki residual
│   ├── full_extraction.yaml         # Szablon promptu pełnej ekstrakcji 2-etapowej (LLM)
│   ├── open_extraction.yaml         # Szablon promptu ekstrakcji cech otwartych (brand, price, residual)
│   └── categories/                  # 22 pliki YAML ze specyficznymi regułami per kategoria
│       ├── dresses.yaml
│       ├── t-shirts.yaml
│       ├── jeans.yaml
│       └── ...
│
├── benchmark/                 # Środowisko testowe i ewaluacyjne
│   ├── run.py                 # Główny runner benchmarku z inkrementalnym zapisem JSON (checkpoint)
│   ├── dataset.py             # Wczytywanie i warstwowe próbkowanie (stratified sampling) zbioru testowego
│   ├── evaluate.py            # Obliczanie metryk: F1, Precision, Recall, Exact Match, percentyle latencji, koszty
│   ├── queries/               # Zbiór 1535 zapytań testowych podzielonych na foldery tematyczne
│   └── results/               # Pliki JSON z wynikami benchmarków (np. benchmark_100_seed42.json)
│
└── tests/                     # Testy jednostkowe offline
    ├── test_query_parsing.py    # 9 testów offline (schematy, pokrycie 22 kategorii, walidacja, brak wycieku)
    └── test_query_schema.py     # Walidacja poprawności wartości etykiet w zapytaniach benchmarkowych
```

---

## ⚙️ Dostępne konfiguracje pipeline'u

Wszystkie konfiguracje są zdefiniowane w słowniku `CONFIGS` w [`parser.py`](parser.py):

| Klucz konfiguracji | Architektura | Model LLM / Dostawca | Etapy pipeline'u |
| :--- | :---: | :--- | :--- |
| **`full_qwen`** *(domyślna)* | **2-step (Full)** | **Qwen 3.8 27B** (Cerebras, `reasoning: none`) | Jev 1.14 (Kategoria) → Qwen 3.8 27B (Pełna ekstrakcja) |
| **`full_gpt_oss`** | **2-step (Full)** | **GPT-OSS-120B** (Cerebras, `reasoning: low`) | Jev 1.14 (Kategoria) → GPT-OSS-120B (Pełna ekstrakcja) |
| **`full_gemini`** | **2-step (Full)** | **Gemini 3.5 Flash-Lite** (Vertex AI) | Jev 1.14 (Kategoria) → Gemini 3.5 Flash-Lite |
| **`split_qwen`** | **3-step (Split)** | **Qwen 3.8 27B** (Cerebras, `reasoning: none`) | Jev (Kategoria) → Jev (Cechy zamknięte) → Qwen (Brand/Price/Residual) |
| **`split_gpt_oss`** | **3-step (Split)** | **GPT-OSS-120B** (Cerebras, `reasoning: low`) | Jev (Kategoria) → Jev (Cechy zamknięte) → GPT-OSS (Brand/Price/Residual) |
| `single_qwen` | 1-step | Qwen 3.8 27B | Kategoria, filtry i residual w jednym wywołaniu |
| `single_gpt_oss` | 1-step | GPT-OSS-120B | Kategoria, filtry i residual w jednym wywołaniu |

Oba warianty jednoetapowe korzystają z tych samych instrukcji klasyfikacji, reguł ekstrakcji i definicji cech wszystkich 22 kategorii.

---

## 🛠️ Dostępne skrypty i CLI

### 1. Parsowanie pojedynczych zapytań (`parser.py`)

Umożliwia szybkie przetestowanie parsowania zapytania bezpośrednio z wiersza poleceń:

```bash
# Podstawowe parsowanie (używa domyślnej konfiguracji full_qwen)
.venv/bin/python -m experiments.query_parsing.parser "czarna skórzana kurtka z zamkiem do 300 zł"

# Parsowanie inną konfiguracją (np. full_gemini lub split_qwen)
.venv/bin/python -m experiments.query_parsing.parser "orange trench coat with hood" --config full_gemini

# Wyświetlenie pełnego JSON-a z metadanymi czasów i kosztu
.venv/bin/python -m experiments.query_parsing.parser "damska koszula w paski zara" --json
```

**Dostępne opcje:**
- `query`: Zapytanie tekstowe do sparsowania.
- `--config`: Wybór pipeline'u (`full_qwen`, `full_gpt_oss`, `full_gemini`, `split_qwen`, `split_gpt_oss`). Domyślnie: `full_qwen`.
- `--json`: Format wyjściowy w czystym JSON (zawiera predykcje, czasy etapów i koszt).

---

## 2. Uruchamianie benchmarku (`benchmark/run.py`)

Uruchamia wsadową ewaluację modeli na wybranym zbiorze danych testowych:

```bash
# Szybki benchmark dla N=30 zapytań (wszystkie 5 konfiguracji)
.venv/bin/python -m experiments.query_parsing.benchmark.run --size 30

# Większy benchmark dla N=250 zapytań z losowaniem warstwowym
.venv/bin/python -m experiments.query_parsing.benchmark.run --size 250 --seed 42

# Benchmark tylko dla wybranej konfiguracji (np. full_qwen)
.venv/bin/python -m experiments.query_parsing.benchmark.run --configs full_qwen --size 100

# Pełny benchmark na całym dostępnym zbiorze (1535 zapytań)
.venv/bin/python -m experiments.query_parsing.benchmark.run --all-queries

# Ograniczenie benchmarku tylko do wybranych kategorii
.venv/bin/python -m experiments.query_parsing.benchmark.run --category Dresses --category Shirts --size 50
```

**Dostępne opcje:**
- `--configs`: Konfiguracje do uruchomienia (np. `full_qwen`, `split_qwen` lub `all`). Domyślnie: `all`.
- `--size`: Wielkość próby (liczba całkowita) lub `all`. Wybiera próbę warstwową ze wszystkich 22 kategorii. Domyślnie: `30`.
- `--all-queries`: Flaga równoznaczna z `--size all` (uruchamia wszystkie 1535 zapytań).
- `--seed`: Ziarno losowości dla powtarzalnego próbkowania. Domyślnie: `42`.
- `--category`: Ograniczenie benchmarku do określonej kategorii (można powtarzać flagę).
- `--budget-usd`: Limit budżetu API Jev w USD (domyślnie skalowany automatycznie na podstawie wielkości próby).
- `--output`: Własna ścieżka do pliku wynikowego JSON. Domyślnie: `experiments/query_parsing/benchmark/results/benchmark_<size>_seed<seed>.json`.
- `--fresh`: Wymuszenie ponownego przeliczenia zapytań od zera (ignoruje istniejący checkpoint).

> [!TIP]
> Runner benchmarku zapisuje stan do pliku JSON po **każdym pojedynczym zapytaniu**. Jeśli przerwiesz proces (np. `Ctrl+C`), ponowne uruchomienie z tą samą ścieżką wznowi pracę dokładnie od miejsca przerwania!

---

### 3. Próbkowanie zbioru testowego (`benchmark/dataset.py`)

Narzędzie pomocnicze do inspekcji i eksportu próbek zapytań testowych:

```bash
# Wygenerowanie losowej próby 50 zapytań do pliku CSV
.venv/bin/python -m experiments.query_parsing.benchmark.dataset --size 50 --seed 42 > sample_50.csv
```

**Dostępne opcje:**
- `--size`: Liczba zapytań lub `all`.
- `--seed`: Ziarno losowości (domyślnie `42`).
- `--category`: Ograniczenie do wybranej kategorii.

- `--exclude`: Plik lub katalog zapytań do wykluczenia; opcję można powtarzać. Obsługuje CSV, JSON, JSONL, wyniki benchmarku z polem `queries`, katalogi CSV oraz TXT z jednym `query_id` na wiersz.

Przykład losowania 100 zapytań bez powtórzeń z wcześniejszego benchmarku:

```bash
.venv/bin/python -m experiments.query_parsing.benchmark.dataset \
  --size 100 --seed 42 \
  --exclude experiments/query_parsing/benchmark/results/benchmark_50_seed42.json \
  > sample_100.csv
```

Eksport zawiera `query_id`: SHA-256 tekstu po normalizacji Unicode NFC, ujednoliceniu wielkości liter i białych znaków. Gdy plik wykluczeń zawiera tekst `query`, identyfikator jest obliczany z niego; wystarczy też samo pole `query_id` albo lista identyfikatorów w JSON/TXT. Wykluczenia stosowane są przed losowaniem i rozdziałem miejsc między kategorie. W tym trybie usuwane są również duplikaty z puli kandydatów. Liczby wykluczonych i pozostałych zapytań trafiają na stderr, a stdout zawiera wyłącznie CSV. Za mała pula po wykluczeniach powoduje błąd.

API `load_dataset_rows(..., exclude=[Path(...)])` obsługuje te same wykluczenia. Runner benchmarku może odczytać wyeksportowany plik CSV jako własny dataset. Wykluczanie nie wykrywa parafraz i nie gwarantuje niezależności od przykładów wcześniej użytych do dopracowywania parsera. Losowanie nadal korzysta z istniejącej puli; nie generuje nowych treści.


---

### 4. Uruchamianie testów jednostkowych

Wszystkie testy w `experiments/query_parsing/tests/` są testami offline – wykonują się błyskawicznie bez konieczności połączenia z płatnymi API:

```bash
.venv/bin/python -m unittest discover -s experiments/query_parsing/tests -v
```

Testy sprawdzają m.in.:
- Pokrycie wszystkich 22 kategorii i integralność kryteriów katalogu.
- Poprawność schematów JSON dla Vertex AI i Cerebras.
- Brak wycieku danych (*zero data leakage*) między 110 przykładami few-shot a bazą zapytań benchmarkowych.
- Poprawność mapowania reguł, operatorów i walidatora odpowiedzi.
- Działanie parsera w trybie offline przy użyciu mocków.

---

## 💻 Użycie jako biblioteka Python (API)

### Proste wywołanie funkcyjne (`parse_query`)

Najprostszy sposób na sparsowanie zapytania w aplikacji:

```python
from experiments.query_parsing import parse_query

# Podstawowe parsowanie (domyślnie full_qwen)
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

# Parsowanie z dołączeniem metadanych o czasie i kosztach
result_with_meta = parse_query("polo big and tall", config="full_qwen", include_meta=True)
print(result_with_meta["_meta"]["total_latency_seconds"])  # np. 0.684
print(result_with_meta["_meta"]["total_cost_usd"])        # np. 0.0017
```

### Zaawansowane: Klasa `QueryParser` (Thread-safe singleton)

Dla serwisów webowych, mikroserwisów FastAPI/Flask i workerów zaleca się użycie instancji `QueryParser`, która utrzymuje pulę połączeń HTTP i sesje autoryzacyjne:

```python
from experiments.query_parsing import QueryParser

# Inicjalizacja parsera (wczytuje katalog i przygotowuje klientów)
parser = QueryParser()

# Opcjonalny warmup połączeń sieciowych przy starcie aplikacji
warmup_times = parser.warmup(["full_qwen"])
print("Połączenia rozgrzane:", warmup_times)

# Wydajne parsowanie zapytań w pętli obsługi żądań
res = parser.parse("white silk blouse with long sleeves", config="full_qwen")
```

---

## Wyniki benchmarku

Po aktualizacji promptów zapisano wynik dla 100 zapytań (seed 42, `full_qwen`).
Wyniki wcześniejszych przebiegów dla 5, 30 i 250 zapytań są w historii Git.

Porównanie wariantów na tej samej próbie:

```sh
.venv/bin/python -m experiments.query_parsing.benchmark.run --size 100 --seed 42 --configs full_qwen single_qwen single_gpt_oss
```

---

## 🔑 Zmienne środowiskowe i wymagania

W głównym katalogu projektu powinien znajdować się plik `.env` zawierający klucze do dostawców API:

```env
# Klucz API do OpenRouter (dla Jev 1.14: kategoryzacja i cechy zamknięte)
OPENROUTER_API_KEY=sk-or-v1-...

# Klucz API do Cerebras (dla Qwen 3.8 27B oraz GPT-OSS-120B)
CEREBRAS_API_KEY=csk-...

# Opcjonalnie dla Vertex AI (Gemini 3.5 Flash-Lite):
GOOGLE_CLOUD_PROJECT=project-3a86f100-1aae-4780-84b
GOOGLE_CLOUD_LOCATION=global
```

W przypadku korzystania z Vertex AI wymagane jest aktywne uwierzytelnienie Google Cloud Application Default Credentials (`gcloud auth application-default login`).
