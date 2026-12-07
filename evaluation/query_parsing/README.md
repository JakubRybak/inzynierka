# Ewaluacja query parsing

Samodzielna, fizyczna kopia parsera z `experiments/query_parsing`, ze schematami i definicjami cech skopiowanymi z `feature_extraction/`. Źródła i hashe zapisuje `snapshot.json`. Runtime nie importuje kodu ani promptów z tych katalogów; współdzielone jest jedynie uwierzytelnienie API z głównego `.env` lub zmiennych środowiska oraz biblioteki Python.

Metoda jest ustalona w `run.py`: **full_qwen**, czyli klasyfikacja kategorii Jev 1.14, następnie filtry i residual przez Qwen 3.8 27B w Cerebras, temperature 0 i reasoning_effort none. Pozostałe implementacje zachowano w kopii źródeł dla zgodności; runner ewaluacji ich nie uruchamia.

Zbiór `test_100_seed42.csv` zawiera 100 zapytań wylosowanych ze starej puli z wykluczeniem poprzednich 50. To rozłączna próbka tekstowa, nie nowo napisany, niezależny od wcześniejszego rozwoju zbiór. Oczekiwane odpowiedzi pochodzą z puli eksperymentalnej. Nie zmieniamy ich ani promptów po obejrzeniu wyników. Kontrola przed wykonaniem odrzuca pokrycie z przykładami few-shot.

```bash
# Walidacja i zamrożenie wejść, bez API
.venv/bin/python -m evaluation.query_parsing.run
# Płatne wykonanie; checkpoint po każdym zapytaniu
.venv/bin/python -m evaluation.query_parsing.run --execute
```

Wyniki są w `results/evaluation_100.json`, a hash kodu, promptów i zbioru w `results/manifest.json`. Wznowienie wykorzystuje zapisane etapy. Limit 1 USD w skopiowanym runnerze dotyczy klienta Jev; koszt Qwen jest raportowany oddzielnie i nie jest objęty tym limitem. Klienci wykonują też rozgrzewkę połączeń, której koszt nie jest wliczony w metryki zapytań. Kod i prompty ekstrakcji pozostają takie jak w źródłach, z wyjątkiem lokalizacji schematów i definicji w `core/catalog.py`.
