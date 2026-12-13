# Zbiór ewaluacyjny ekstrakcji cech

`dataset/products.json` zawiera **220 produktów, po 10 na każdą z 22 kategorii**, z kompletem 2080 wartości cech. W rekordzie `product` są tytuł, opis, surowy skład, płeć, kategoria i ścieżki wszystkich zdjęć. W `annotation` są niezależnie przypisane etykiety, notatki oraz ścieżki dwóch obejrzanych widoków (pierwszego i trzeciego, ewentualnie ostatniego dostępnego).

## Dane wejściowe

Podobnie jak eksperymenty, runner wczytuje gotowy `dataset/products.json` przez
`shared.common.load_dataset`. Sprawdza unikalność ID, liczebność zbioru (220 produktów,
po 10 na kategorię), zgodność tożsamości anotacji i kompletność nazw cech względem
schematu. Nie losuje ani nie podmienia produktów i nie sprawdza przed ekstrakcją,
czy skład jest parsowalny lub czy produkt przejdzie etap keywordów.

Plik zachowuje dokładnie dotychczasowe produkty, dane źródłowe i anotacje ewaluacji.
Wyniki dotyczą tego zbioru i nie stanowią bezstronnego pomiaru jakości systemu
na całym katalogu.

Skład jest analizowany podczas właściwej ekstrakcji keywordów, według tych samych
reguł co w eksperymentach. Produkt odrzucony przez ekstraktor pozostaje wraz
z `exclusion_reasons` w `keywords/products.json` i zwiększa licznik `excluded`.
Nie trafia do LLM; w `combined/products.json` zachowuje status `excluded`,
a jego końcowe cechy nie otrzymują punktów.

## Anotacje

Etykiety i notatki merytoryczne znajdują się w `annotation.features` oraz
`annotation.notes` każdego rekordu w `dataset/products.json`.

Definicje etykiet są fizycznymi kopiami kontraktów (`schema/`) i opisów
(`annotation_definitions/`) ze zbioru eksperymentalnego. Zdjęcia pozostają
w `data/processed/fashiongen`. Runtime ewaluacji nie importuje kodu produkcyjnego
ani eksperymentalnego.

## Uruchamianie ewaluacji

Niezależna kopia kodu znajduje się w `keywords/`, `llm/` i `shared/`. Źródłowe hashe plików i commit zapisuje `code_snapshot.json`. Konfiguracja w `config/extraction.json` została skopiowana z zapisanego eksperymentu `lite_low_medium`: Gemini 3.5 Flash-Lite, thinking LOW, media resolution MEDIUM, temperature 0, bez reference, maksymalnie 32768 tokenów wyjściowych (łącznie z thinkingiem). Klient, reguły, prompty, schemat odpowiedzi i walidacja są skopiowane fizycznie; zmiana produkcji lub eksperymentów nie zmieni ewaluacji.

```bash
# Wykonuje i ocenia keywords, zapisuje prompty LLM; bez połączenia z API
.venv/bin/python -m evaluation.feature_extraction.run

# Keywords i następnie płatne uzupełnianie wyłącznie brakujących cech
.venv/bin/python -m evaluation.feature_extraction.run --execute

# Inny nowy katalog wyników i limit całego przebiegu, obejmujący rezerwy
.venv/bin/python -m evaluation.feature_extraction.run \
  --output evaluation/feature_extraction/results/new_run \
  --budget-usd 2 --execute

# Testy offline; wyniki testowe trafiają wyłącznie do katalogów tymczasowych
.venv/bin/python -m unittest evaluation.feature_extraction.tests.test_pipeline
```

Domyślny katalog to `results/lite_low_medium`. Zawiera:

- `manifest.json`: hash datasetu, anotacji, kodu, promptów, zdjęć, predykcji reguł i konfigurację z budżetem. Zmiana tych wejść blokuje wznowienie; należy wtedy zachować stary przebieg i wybrać nowy katalog.
- `keywords/products.json` i `keywords/summary.json`: predykcje, źródła przypisań, poprawność i pokrycie reguł. Wyniki nie służą zmianie anotacji.
- `llm/prompts/` i `llm/requests/`: dokładne prompty oraz trwały zapis każdej próby API, odpowiedzi, tokenów i kosztu.
- `llm/products.json` i `llm/summary.json`: ocena tylko cech brakujących po keywordach; liczba odebranych i dopuszczalnych odpowiedzi, accuracy, F1 i koszty.
- `combined/products.json` i `combined/summary.json`: cechy po obu etapach oraz ocena wszystkich cech, łącznie z błędami keywordów. LLM nie nadpisuje wcześniej ustalonych wartości.
- `summary.json` i `REPORT.md`: wspólne podsumowanie, generowane po wykonaniu fazy LLM również przy przerwaniu lub błędzie. Niepełny przebieg ma `complete: false`.

Po niedopuszczalnej odpowiedzi LLM zachowujemy przypisania reguł, a za brakujące cechy nie przyznajemy punktów. Poprawna strukturalnie odmowa na poziomie produktu (`out_of_category`, `unusable_product`) oznacza brak końcowych cech produktu. Nierozstrzygnięte wywołania pozostają w historii z rezerwą kosztową. Nie ma automatycznych płatnych napraw ani ponowień błędów transportu lub niedopuszczalnych odpowiedzi. Przy wznowieniu poprawnie zakończone wywołania są wykorzystywane z dysku bez ponownego opłacania. `complete` oznacza przetworzenie wszystkich zaplanowanych produktów, a nie otrzymanie poprawnej odpowiedzi dla każdego; osobne liczniki pokazują braki i błędy walidacji.

Limit domyślnie wynosi 2 USD. Rezerwa uwzględnia maksymalne wyjście; dlatego może zatrzymać przebieg przed osiągnięciem 2 USD rzeczywistego zużycia. Koszt znany z tokenów jest raportowany oddzielnie od rezerw wywołań o niepewnym koszcie. Ceny pochodzą z zamrożonej konfiguracji eksperymentu i nie są odczytem faktury.

### Definicje metryk

Accuracy cechy wymaga dokładnej zgodności: listy porównujemy jako zbiory, a udziały składu materiałowego z tolerancją poniżej 0,01 punktu procentowego dla każdej wartości. Raport pokazuje poprawność względem wszystkich żądanych cech oraz poprawność warunkową na przypisaniu i pokrycie.

F1 rozbija wartości listowe na etykiety. Macro-F1 jest średnią po cechach z macro-F1 obliczonego dla klas występujących w anotacjach danej cechy. Weighted F1 jest średnią po cechach z F1 ważonego liczebnością klas. Label micro-F1 agreguje TP/FP/FN wszystkich etykiet. `outside_schema` jest błędną przewidzianą etykietą (FP oraz FN za brak prawidłowej wartości), a brak wartości dodaje tylko FN. Mapowania procentowe składu nie wchodzą do F1; są oceniane przez dokładność. Liczba pominiętych w F1 mapowań jest jawna. Definicje odpowiadają obliczeniom porównania wariantów Flash-Lite; zakres ocenianych cech różni się między etapami, więc ich wyniki F1 nie są bezpośrednio wymienne.

Przygotowanie kodu sprawdzają testy offline na całych 220 produktach i odpowiedziach symulowanych. Istniejące zapisane wyniki pochodzą ze wcześniejszej wersji kodu; po zmianach użyj nowego katalogu wyników, ponieważ manifest blokuje wznowienie z innym hashem kodu.
