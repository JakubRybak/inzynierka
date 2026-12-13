# Eksperymenty ekstrakcji cech

Kod eksperymentów jest samodzielną kopią implementacji, zamrożoną 6 grudnia 2026, następnie rozszerzoną o samodzielny moduł budowania embeddingów. Nie importuje kodu z produkcyjnego `feature_extraction/` ani nie odczytuje jego konfiguracji, słowników, promptów, referencji lub embeddingów. Plik `config/snapshot.json` zapisuje źródłowy commit i hashe kopiowanych plików.

Dwa etapy korzystają z jednej zamrożonej próbki: **220 produktów, po 10 na każdą z 22 kategorii**.

```text
feature_extraction/
├── dataset/
│   ├── products.json       # dane wejściowe, ścieżki zdjęć i anotacje
│   └── references/         # lokalny bank, metadane i dostępne embeddingi
├── keywords/
│   ├── run.py             # poprawność i pokrycie
│   ├── engine.py          # zamrożona kopia ekstraktora
│   └── definitions/       # lokalne reguły
├── llm/
│   ├── run.py             # domyślnie bez referencji i bez płatnych wywołań
│   ├── evaluation.py      # walidacja i ocena tylko brakujących cech
│   ├── compare.py         # zestawienie zakończonych przebiegów do CSV
│   └── results/           # osobne katalogi wyników
├── embeddings/            # samodzielne budowanie embeddingów obrazu i tekstu
├── schema/                # lokalne kontrakty cech
├── config/                # extraction.yaml, variants.json, snapshot.json
├── requirements.txt       # zależności bibliotek
└── shared/                # dane, konfiguracja, walidacja, zapis i metryki
```

## Dane i ograniczenia

`dataset/products.json` jest wspólnym wejściem obu runnerów. Zdjęcia są wskazane ścieżkami względem katalogu FashionGen z lokalnego `config/extraction.yaml`; nie są duplikowane. Dane produktów i anotacje są zapisane bezpośrednio w próbce. Anotacji testowych nigdy nie wysyłamy modelowi jako przykładów.

Wynik nie stanowi bezstronnego pomiaru jakości ekstraktora na całym katalogu.

## 1. Keywords

Z katalogu repozytorium:

```bash
.venv/bin/python -m experiments.feature_extraction.keywords.run
```

Runner wykorzystuje lokalną, zamrożoną kopię `extract_product`. Zapisuje `products.json`, `summary.json` i `manifest.json` w `keywords/results/baseline`. Ocenia cały etap deterministyczny, rozdzielając źródła `keyword`, `parser`, `source_column`, `default` i `derived_rule`. Raportuje pokrycie, poprawność przypisanych wartości i poprawność względem wszystkich cech, również per kategoria i cecha. Brak przypisania nie jest poprawną odpowiedzią.

Produkty odrzucone przez keywordy pozostają w wynikach tego etapu wraz z powodami
odrzucenia. Nie blokują porównania LLM: runner pomija ich wywołania, a ich liczbę
zapisuje w `plan.json` jako `keyword_excluded_products`. Manifest zachowuje wszystkie
ID próbki w `product_ids` oraz ID produktów zaplanowanych dla LLM w `llm_product_ids`.
Metryki etapu LLM dotyczą wyłącznie cech produktów przekazanych do tego etapu.

Nowy runner nie korzysta ze starych predykcji do generowania nowych wyników. Bez wykonania tego etapu runner LLM nie rozpocznie pracy.

## 2. LLM bez referencji

Konfiguracje: Flash-Lite 3.5 MINIMAL, LOW, MEDIUM oraz Flash 3.8 LOW, każda z media resolution LOW i MEDIUM. LLM dostaje tylko cechy nieustalone w zapisanym wyniku keywordów. Zachowujemy skopiowane definicje, schemat odpowiedzi, instrukcję systemową i wszystkie zdjęcia produktu. W wariancie bez referencji usuwamy wyłącznie przykłady referencyjne i ich wprowadzenie. Nie potrzeba embeddingów.

Poniższe polecenia pokazują sposób przygotowania i wykonania przebiegu. Dla nowego eksperymentu należy użyć nowego katalogu wynikowego i zgodnego z aktualnym kodem wyniku keywordów. Zapisany `no_references` ma historyczny hash kodu sprzed dodania modułu embeddingów, więc obecny runner odmówi jego wznowienia.

Przygotowanie wszystkich promptów **bez połączenia z API**:

```bash
.venv/bin/python -m experiments.feature_extraction.llm.run \
  --output experiments/feature_extraction/llm/results/no_references
```

Późniejsze płatne wykonanie wymaga jawnego `--execute`:

```bash
.venv/bin/python -m experiments.feature_extraction.llm.run \
  --output experiments/feature_extraction/llm/results/no_references \
  --budget-usd 10 --execute
```

Domyślnie 1760 zapytań, jeśli każdy produkt ma brakujące cechy. `--limit-per-category 1` przygotowuje tę samą deterministyczną próbkę 22 produktów we wszystkich konfiguracjach. Dla pilotażu należy podać osobny katalog wynikowy. `--variants lite_medium` i `--resolutions MEDIUM` ograniczają porównanie. Nazwy dostępnych wariantów są w `config/variants.json`.

Wyniki zawierają surowe odpowiedzi API, prompty, zużycie tokenów odpowiedzi i thinkingu, koszt, czas, walidację, przypisania i porównania z anotacjami. Wszystkie odpowiedzi, także niedopuszczalne, liczą się do mianownika oceny brakujących cech. `unusable_product` i `out_of_category` mogą być strukturalnie dopuszczalne, ale nie otrzymują punktów za cechy. Przypisania keywordów pozostają nienaruszone. Pełne produkty są zapisywane tylko po poprawnej walidacji odpowiedzi.

## 3. Wpływ referencji

Po wyborze konfiguracji można wykonać ją ponownie z **dwoma niezależnymi referencjami**, zachowując dataset, ustawienia i wynik keywordów. Zapisany eksperyment wykorzystuje Flash-Lite 3.5 LOW / media MEDIUM (`lite_low_medium`):

```bash
.venv/bin/python -m experiments.feature_extraction.llm.run \
  --variants lite_low --resolutions MEDIUM --references \
  --output experiments/feature_extraction/llm/results/with_references \
  --budget-usd 10 --execute
```

Referencje pobierane są lokalną kopią mechanizmu podobieństwa obraz/tekst z banku w `dataset/references`. Także metadane katalogowe referencji i dostępny eksport embeddingów zostały skopiowane do tego katalogu. Bank nie rośnie o testowane produkty ani ich predykcje. Runner odrzuca nakładanie się banku i próbki testowej. Brakujące lub nieaktualne embeddingi powodują błąd przed zapytaniami; nie generujemy ich automatycznie. Lokalny eksport jest kompletny: zawiera embeddingi obrazu i tekstu dla 660 produktów (220 testowych i 440 referencyjnych), po 660 wektorów na modalność. Przygotowuje je samodzielny moduł `embeddings/`. Koszt zapisany w manifeście eksportu wynosi około 0,0823 USD i jest oddzielony od kosztów LLM.

Dla przebiegów ze zgodnymi manifestami porównanie wykonuje się następująco:

```bash
.venv/bin/python -m experiments.feature_extraction.llm.compare \
  experiments/feature_extraction/llm/results/no_references \
  experiments/feature_extraction/llm/results/with_references \
  --output experiments/feature_extraction/llm/results/comparison.csv
```

Porównanie wymaga zgodnych hashy datasetu i wyników keywordów oraz identycznych identyfikatorów produktów. Skrypt przelicza zapisane metryki i sprawdza poprawność punktacji cech. Dla tej samej nazwy wariantu wymaga identycznej konfiguracji modelu oraz promptów docelowych: instrukcji systemowej, definicji, schematu odpowiedzi, danych produktu i zawartości zdjęć. W porównaniu z referencjami pomija wyłącznie jawny blok przykładów referencyjnych. Różnica hasha całego kodu powoduje ostrzeżenie, a nie blokadę eksportu. Historyczne manifesty pozostają niezmienione.

Wspólne zestawienie zapisanych przebiegów znajduje się w `llm/results/comparison.csv`.

CSV zawiera konfigurację, użycie referencji, dopuszczalność, accuracy brakujących cech, pokrycie, średnią accuracy kategorii, koszt, czas i tokeny. Wpływ referencji porównujemy wyłącznie między wierszami o tej samej konfiguracji.

## Zapisane wyniki

- `keywords/results/baseline`: 220 produktów; etap deterministyczny przypisał poprawnie 923 z 2080 wartości cech (100% poprawności przypisań, 44,38% pokrycia na próbce 220 produktów).
- `llm/results/no_references`: osiem konfiguracji, po 220 odebranych odpowiedzi; łącznie 1760 odpowiedzi, z czego 1758 przeszło walidację. Pięć brakujących odpowiedzi po błędach transportu uzupełniono jednorazowymi ponowieniami. Pierwotne próby i rezerwy kosztowe pozostały w historii; szczegóły zawiera `retry_log.json`.
- `llm/results/with_references`: konfiguracja `lite_low_medium`, 220 odebranych odpowiedzi, 219 przechodzi walidację.

Accuracy LLM mierzy zgodność wszystkich **1157 wartości cech pozostawionych po etapie deterministycznym** z anotacjami. Niepoprawna walidacja całej odpowiedzi oznacza brak punktów za wszystkie żądane cechy tego produktu. F1 nie jest obecnie obliczane.

| Flash-Lite 3.5 LOW / media MEDIUM | Accuracy | Koszt LLM z tokenów |
|---|---:|---:|
| Bez referencji | 89,11% | 0,376134 USD |
| Z referencjami | 87,81% | 0,532626 USD |

W tej konfiguracji referencje obniżyły accuracy o 1,30 punktu procentowego. Wynik nie dowodzi poprawy dzięki referencjom. Najwyższe accuracy bez referencji uzyskał Flash 3.8 LOW / media LOW: 91,01%. Szczegółowe wyniki bez referencji są w `llm/results/no_references/REPORT.md`, `comparison.csv` i `cost_breakdown.json`; wyniki z referencjami są w odpowiednich plikach `summary.json` i `products.json` w `with_references`.

## Koszty, wznawianie i wersjonowanie

- Standardowy runner wykonuje zapytania sekwencyjnie. Podczas wznowienia zapisanego benchmarku bez referencji przetwarzano do czterech konfiguracji równolegle. Domyślnie jedna próba na produkt/konfigurację; bez automatycznych płatnych napraw odpowiedzi.
- `--budget-usd` to wspólny limit dla wszystkich konfiguracji w katalogu przebiegu, obejmujący zachowane rezerwacje. Przed zapytaniem rezerwowany jest koszt maksymalnego wyjścia. Limit może zatrzymać przebieg wcześniej niż osiągnięcie go rzeczywistym kosztem.
- Cennik jest jawny w `config/variants.json`; należy go aktualizować przed nowym przebiegiem. Stawka Flash 3.8 jest promocyjna do 31.12.2026. Koszt to obliczenie z metadanych tokenowych, bez VAT i embeddingów, nie odczyt faktury.
- Manifest blokuje zmianę datasetu, anotacji, kodu, ustawień, promptów lub zdjęć podczas wznowienia. Zmiany wymagają nowego katalogu. Po zmianie kodu eksperymentalnego należy także odtworzyć wynik keywordów w nowym katalogu. Zmiany kodu produkcyjnego nie wpływają na fingerprint eksperymentu.
- Zakończone odpowiedzi są wczytywane z dysku bez ponownego opłacania. Błędny JSON jest zachowany i punktowany jako niepoprawny. Błędy transportu, autoryzacji lub budżetu zatrzymują pracę; niepewne wywołania wymagają inspekcji przed wznowieniem.

## Granice samodzielności

Algorytmy i zasoby konfiguracyjne są kopiami plików, nie symlinkami. Kopia buildera promptów zachowuje tryb bez referencji. Zmodyfikowano jedynie połączenia importów, lokalizację konfiguracji i wczytywanie zamrożonych metadanych. Kod produkcyjny pozostaje bez zmian.

Współdzielone są wyłącznie surowe zdjęcia wskazane w datasetach. Nie kopiujemy całego FashionGen; do przeniesienia eksperymentu potrzebne są te pliki i ustawienie `dataset` w lokalnej konfiguracji. Pozostałe wymagania to biblioteki z `requirements.txt` i uwierzytelnienie Google Cloud przy `--execute`. Brak referencji nie wymaga embeddingów. Lokalny eksport embeddingów obejmuje całą próbkę testową i cały bank referencji.
