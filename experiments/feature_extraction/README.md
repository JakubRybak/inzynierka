# Eksperymenty ekstrakcji cech

Kod eksperymentów jest samodzielną kopią implementacji, zamrożoną 6 grudnia 2026. Nie importuje kodu z produkcyjnego `feature_extraction/` ani nie odczytuje jego konfiguracji, słowników, promptów, referencji lub embeddingów. Plik `config/snapshot.json` zapisuje źródłowy commit i hashe kopiowanych plików.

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
├── schema/                # lokalne kontrakty cech
├── config/                # extraction.yaml, variants.json, snapshot.json
├── requirements.txt       # zależności bibliotek
└── shared/                # dane, konfiguracja, walidacja, zapis i metryki
```

## Dane i ograniczenia

`dataset/products.json` jest wspólnym wejściem obu runnerów. Zdjęcia są wskazane ścieżkami względem katalogu FashionGen z lokalnego `config/extraction.yaml`; nie są duplikowane. Dane produktów i anotacje są zapisane bezpośrednio w próbce. Anotacji testowych nigdy nie wysyłamy modelowi jako przykładów.

Próbka została wyselekcjonowana według zgodności z keywordami. Wynik nie stanowi bezstronnego pomiaru jakości ekstraktora na całym katalogu. Anotacje są wizualnymi ocenami asystenta (`user_verified: false`), a nie zatwierdzonym ground truth. Anotacje wymagają jeszcze rewizji, m.in. pod kątem mapowania materiałów, przed wyciąganiem wniosków o przewadze modelu.

## 1. Keywords

Z katalogu repozytorium:

```bash
.venv/bin/python -m experiments.feature_extraction.keywords.run
```

Runner wykorzystuje lokalną, zamrożoną kopię `extract_product`. Zapisuje `products.json`, `summary.json` i `manifest.json` w `keywords/results/baseline`. Ocenia cały etap deterministyczny, rozdzielając źródła `keyword`, `parser`, `source_column`, `default` i `derived_rule`. Raportuje pokrycie, poprawność przypisanych wartości i poprawność względem wszystkich cech, również per kategoria i cecha. Brak przypisania nie jest poprawną odpowiedzią.

Nowy runner nie korzysta ze starych predykcji do generowania nowych wyników. Bez wykonania tego etapu runner LLM nie rozpocznie pracy.

## 2. LLM bez referencji

Konfiguracje: Flash-Lite 3.5 MINIMAL, LOW, MEDIUM oraz Flash 3.8 LOW, każda z media resolution LOW i MEDIUM. LLM dostaje tylko cechy nieustalone w zapisanym wyniku keywordów. Zachowujemy skopiowane definicje, schemat odpowiedzi, instrukcję systemową i wszystkie zdjęcia produktu. W wariancie bez referencji usuwamy wyłącznie przykłady referencyjne i ich wprowadzenie. Nie potrzeba embeddingów.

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

Po wyborze konfiguracji można wykonać ją ponownie z **dwoma niezależnymi referencjami**, zachowując dataset, ustawienia i wynik keywordów. Przykład dla Lite MEDIUM / media MEDIUM (nie oznacza wyboru zwycięzcy):

```bash
.venv/bin/python -m experiments.feature_extraction.llm.run \
  --variants lite_medium --resolutions MEDIUM --references \
  --output experiments/feature_extraction/llm/results/with_references \
  --budget-usd 10 --execute
```

Referencje pobierane są lokalną kopią mechanizmu podobieństwa obraz/tekst z banku w `dataset/references`. Także metadane katalogowe referencji i dostępny eksport embeddingów zostały skopiowane do tego katalogu. Bank nie rośnie o testowane produkty ani ich predykcje. Runner odrzuca nakładanie się banku i próbki testowej. Brakujące lub nieaktualne embeddingi powodują błąd przed zapytaniami; nie generujemy ich automatycznie. Obecny lokalny eksport embeddingów obejmuje tylko część kategorii, dlatego pełne porównanie z referencjami wymaga ich wcześniejszego przygotowania.

```bash
.venv/bin/python -m experiments.feature_extraction.llm.compare \
  experiments/feature_extraction/llm/results/no_references \
  experiments/feature_extraction/llm/results/with_references \
  --output experiments/feature_extraction/llm/results/comparison.csv
```

CSV zawiera konfigurację, użycie referencji, dopuszczalność, accuracy brakujących cech, pokrycie, średnią accuracy kategorii, koszt, czas i tokeny. Wpływ referencji porównujemy wyłącznie między wierszami o tej samej konfiguracji.

## Koszty, wznawianie i wersjonowanie

- Uruchomienie jest sekwencyjne. Jedna próba na produkt/konfigurację; bez automatycznych płatnych napraw odpowiedzi.
- `--budget-usd` to wspólny limit dla wszystkich konfiguracji w katalogu przebiegu, obejmujący zachowane rezerwacje. Przed zapytaniem rezerwowany jest koszt maksymalnego wyjścia. Limit może zatrzymać przebieg wcześniej niż osiągnięcie go rzeczywistym kosztem.
- Cennik jest jawny w `config/variants.json`; należy go aktualizować przed nowym przebiegiem. Stawka Flash 3.8 jest promocyjna do 31.12.2026. Koszt to obliczenie z metadanych tokenowych, bez VAT i embeddingów, nie odczyt faktury.
- Manifest blokuje zmianę datasetu, anotacji, kodu, ustawień, promptów lub zdjęć podczas wznowienia. Zmiany wymagają nowego katalogu. Po zmianie kodu eksperymentalnego należy także odtworzyć wynik keywordów w nowym katalogu. Zmiany kodu produkcyjnego nie wpływają na fingerprint eksperymentu.
- Zakończone odpowiedzi są wczytywane z dysku bez ponownego opłacania. Błędny JSON jest zachowany i punktowany jako niepoprawny. Błędy transportu, autoryzacji lub budżetu zatrzymują pracę; niepewne wywołania wymagają inspekcji przed wznowieniem.

W ramach przygotowania tego kodu nie uruchomiono nowych eksperymentów ani zapytań API.

## Granice samodzielności

Algorytmy i zasoby konfiguracyjne są kopiami plików, nie symlinkami. Kopia buildera promptów zachowuje tryb bez referencji. Zmodyfikowano jedynie połączenia importów, lokalizację konfiguracji i wczytywanie zamrożonych metadanych. Kod produkcyjny pozostaje bez zmian.

Współdzielone są wyłącznie surowe zdjęcia wskazane w datasetach. Nie kopiujemy całego FashionGen; do przeniesienia eksperymentu potrzebne są te pliki i ustawienie `dataset` w lokalnej konfiguracji. Pozostałe wymagania to biblioteki z `requirements.txt` i uwierzytelnienie Google Cloud przy `--execute`. Brak referencji nie wymaga embeddingów. Ich lokalna kopia pozostaje częściowa, tak jak oryginalny eksport.
