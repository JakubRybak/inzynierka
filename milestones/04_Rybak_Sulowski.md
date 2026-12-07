# Dokument etapu 4 - Ewaluacja

**Projekt inżynierski - Politechnika Warszawska, Wydział MiNI**

- **Projekt:** System wyszukiwania semantycznego w e-commerce z wykorzystaniem modeli językowych
- **Autorzy:** Jakub Rybak, Michał Sulowski
- **Data:** 07.12.2026
- **Wersja:** 1.0

## 1. Cel i zakres dokumentu

Dokument przedstawia weryfikację poprawności implementacji oraz ocenę jakości ekstrakcji cech produktów i parsowania zapytań użytkownika. Obejmuje testy własnego kodu, w tym operacje wejścia-wyjścia i połączenia modułów, porównanie konfiguracji modeli, końcowe pomiary na wydzielonych próbkach oraz przegląd błędów. Krótko podsumowuje również przygotowanie zdjęć służących prezentacji produktów.

Zakres tej części dokumentacji nie obejmuje rankingu, jego ewaluacji ani pomiarów całej ścieżki wyszukiwania; są opracowywane oddzielnie. Nie przeprowadzano badania użyteczności z udziałem użytkowników. Raportowane metryki opisują poprawność techniczną i zgodność wyników z anotacjami, a nie użyteczność interfejsu.

Nie trenowano własnych modeli bazowych. Korzystano z gotowych modeli przez API, a eksperymenty dotyczyły wyboru modelu, poziomu thinking, rozdzielczości obrazu, wykorzystania przykładów referencyjnych i organizacji parsowania zapytania. Nie jest to strojenie wag modelu.

### 1.1. Rozdzielenie eksperymentów i ewaluacji

Zbiory eksperymentalne służyły porównaniu wariantów. Po wyborze metody przygotowano osobne próbki do końcowej oceny: 220 produktów i 100 zapytań. Kod w `evaluation/` jest fizyczną kopią potrzebnych implementacji, promptów, definicji i schematów. Nie importuje kodu produkcyjnego ani eksperymentalnego. Ogranicza to ryzyko zmiany eksperymentu wskutek późniejszych zmian aplikacji.

Definicje próbek, listy wykluczeń, ustawienia, hashe wejść i wyniki są zapisane w repozytorium. Rozłączność próbek nie oznacza pełnej niezależności od wcześniejszego rozwoju: ograniczenia anotacji i doboru danych opisano w rozdziałach 4-6.

## 2. Testy implementacji i operacji wejścia-wyjścia

### 2.1. Sposób wykonania

Testy napisano w standardowym `unittest` Pythona. Zastosowano `unittest.mock` do symulowania odpowiedzi API, błędów sieciowych i wybranych awarii zapisu. Dane wejściowe powstają w katalogach tymczasowych: są to małe CSV, HDF5, JSON/JSONL, Parquet i obrazy o znanych pikselach.

Wspólny runner `run_tests.py` blokuje połączenia sieciowe i zapytania DNS. Testy nie wywołują płatnych API, nie pobierają modeli ani nie wymagają GPU. Kod przetwarzania danych, walidacji, klientów HTTP i zapisu pozostaje rzeczywisty; podstawiane są zewnętrzne odpowiedzi lub usługi. Istniejący test lokalnego pilota korzysta z jego cache, jeżeli konfiguracja jest dostępna; bez niej jest pomijany.

Raport wygenerowano 07.12.2026, przy użyciu Python 3.10.22. Weryfikowane źródła są zapisane w commicie `57a64032` brancha `tests`. Testy wykonano przed commitem na tych samych plikach testowych; ich SHA-256 są w załączonym raporcie JSON.

### 2.2. Wynik zbiorczy

| Zakres | Metody testowe | Zaliczone | Błędy / pominięte |
| --- | --- | --- | --- |
| Przygotowanie danych: produkcja | 7 | 7 | 0 / 0 |
| Przygotowanie zdjęć: produkcja | 7 | 7 | 0 / 0 |
| Query parsing: produkcja | 11 | 11 | 0 / 0 |
| Feature extraction: produkcja | 83 | 83 | 0 / 0 |
| Narzędzia eksperymentalne query parsing | 20 | 20 | 0 / 0 |
| Kod ewaluacji feature extraction | 5 | 5 | 0 / 0 |
| Łącznie | 133 | 133 | 0 / 0 |

Czas wykonania całego zestawu wyniósł **31,54 s**. Liczby oznaczają metody testowe; część metod zawiera wiele przypadków `subTest`. Produkcyjny kod obejmuje 108 metod, a narzędzia eksperymentalne i ewaluacyjne 25. Ich testy nie są przedstawiane jako dowód pokrycia aktualnych kopii produkcyjnych. Tabela nie obejmuje oddzielnych testów aplikacji ani rankingu.

### 2.3. Zakres sprawdzeń

| Moduł | Sprawdzane zachowania |
| --- | --- |
| Przygotowanie danych | Priorytet mapowania kategorii, wykluczenia, błędna taksonomia; CSV z Unicode, cudzysłowami i nowymi liniami; eksport PNG z zachowaniem pikseli; miniaturowy przebieg HDF5 → produkty i zdjęcia z wieloma ujęciami. |
| Przygotowanie zdjęć | Wybór głównego lub wszystkich ujęć; walidacja maski; białe, czarne i częściowe maski; barwienie tła; atomowy zapis i sprzątanie po awarii; rzeczywiste kodowanie i odczyt WebP. |
| Query parsing | Przekazanie kategorii do ekstraktora, zachowanie filtrów i residualu, negacje, nieobsługiwana kategoria bez wywołania Qwena, błędne kategorie i filtry, uszkodzony JSON, HTTP 400/401/429/503, timeouty, limit ponowień, redakcja klucza API i sumowanie metadanych. |
| Feature extraction | Reguły i schematy, skład procentowy, konflikty i zależności cech, kompletność promptów, walidacja odpowiedzi, brak nadpisywania ustaleń reguł, budżet, cache, wznowienia, embeddingi i tryb batch. |
| I/O i integracja ekstrakcji | Odczyt katalogu i listy wyboru, powiązanie zdjęć z ID, brakujące i powielone ID, pełny pipeline z symulowanym HTTP, pomijanie produktów wykluczonych, zgodność JSONL/Parquet, przerwanie po otrzymaniu opłaconej odpowiedzi oraz uszkodzony checkpoint. |

Przykładowy test integracyjny ekstrakcji zaczyna się od rzeczywistych plików CSV i PNG, uruchamia reguły, przekazuje tylko brakujące cechy do rzeczywistego klienta z podstawioną odpowiedzią HTTP i sprawdza końcowy zapis. Test wznowienia przerywa proces po otrzymaniu odpowiedzi modelu i potwierdza, że ponowne uruchomienie nie wysyła jej drugi raz. Test awarii zapisu maski sprawdza zachowanie poprzedniego pliku i usunięcie niepełnego pliku tymczasowego.

### 2.4. Wykryty i poprawiony defekt

Nowy test eksportu PNG wykrył, że `write_png` akceptował tablicę o zerowej szerokości lub wysokości i mógł zapisać niepoprawny obraz. Dodano sprawdzenie dodatnich wymiarów przed zapisem. Test obejmuje również zły typ danych, obraz w skali szarości, RGBA i tablicę jednowymiarową. Niepoprawne wejście kończy się wyjątkiem i nie tworzy pliku.

Testy regresyjne nie dowodzą merytorycznej trafności predykcji modeli. Potwierdzają zachowanie implementacji w określonych scenariuszach; tę część uzupełniają pomiary opisane dalej.

### 2.5. Odtworzenie raportu

Polecenia wykonuje się w checkoutcie kodu, np. na branchu `tests`, po przygotowaniu zależności modułów:

```bash
.venv/bin/python run_tests.py
.venv/bin/python run_tests.py --suite production
.venv/bin/python run_tests.py --suite tooling
```

Runner zapisuje log i `summary.json` w `test_reports/`. Załącznik `04_test_results.json` jest kopią raportu wykonanego przebiegu, obejmującą listę modułów, liczby testów, czas i hashe źródeł. Nie wprowadzano wymogu 100% pokrycia kodu ani minimalnej liczby metod testowych.

## 3. Przygotowanie zdjęć

Zdjęcia są przygotowywane dla warstwy prezentacji. W opisanych pomiarach ekstrakcji cech model korzysta z oryginalnych obrazów wskazanych w próbce; poprawa zdjęć aplikacji nie jest dodatkowym etapem wejściowym tych pomiarów.

### 3.1. Powiększanie obrazu

Porównanie 15 zdjęć FashionGen obejmowało powiększenie z 256 × 256 do 1024 × 1024 pikseli. W zapisanym raporcie podano czasy dla Apple Silicon M1 Pro z 32 GB RAM:

| Metoda | Czas na zdjęcie | Charakterystyka |
| --- | --- | --- |
| Lanczos + Unsharp | 27,8 ms | Interpolacja i wyostrzenie; punkt odniesienia. |
| 4xRealWebPhoto DAT-2 | 3157 ms | Powiększenie całego obrazu. |
| DAT-2 + GFPGAN | 3770 ms | Powiększenie i osobne odtworzenie wykrytych twarzy. |
| Stable Diffusion x4 | 24500 ms | Metoda generatywna, 12 kroków odszumiania. |

Przyjęto DAT-2 z GFPGAN, zgodnie z istniejącą implementacją. Raport HTML umożliwia porównanie ubrań, krawędzi i twarzy. Około 3,77 s na zdjęcie jest kosztem przygotowania offline, nie każdego wyszukiwania. Wyniki stanowią porównanie czasów i ocenę wizualną; nie przeprowadzono ilościowego pomiaru zachowania wszystkich detali odzieży ani badania z użytkownikami. Rekonstrukcja może wprowadzać szczegóły niewystępujące w oryginale.

### 3.2. Maska i kolor tła

Porównano GrabCut, U²-Net Lite i BiRefNet Lite Matting. Raport pokazuje maski oraz kontury na obrazach wejściowych. Zapisany plik pomiarowy deklaruje próbkę 100 produktów; średnie czasy generacji maski, wraz z przygotowaniem i zmianą rozmiaru, wynoszą:

| Metoda | Średni czas |
| --- | --- |
| GrabCut | 219,23 ms |
| U²-Net Lite | 92,22 ms |
| BiRefNet Lite Matting | 521,60 ms |

Wykorzystywana implementacja opiera się na BiRefNet Lite Matting. Nie jest to wybór najszybszego wariantu; uzasadnienie wizualne dotyczy jakości granic pierwszego planu. Brak ręcznie oznaczonych masek nie pozwala interpretować tego porównania jako pomiaru IoU lub dokładności segmentacji.

Osobno porównano pięć odcieni tła: `#F4F3F7`, `#F2F2F2`, `#E8E8E8`, `#E2E4E8` i `#D4D4D4`. W aplikacyjnej funkcji barwienia zapisano `#F4F3F7`. Jest to decyzja prezentacyjna, a nie wynik benchmarku trafności wyszukiwania. Testy kodu z rozdziału 2 sprawdzają techniczną poprawność masek, barwienia i eksportu.

## 4. Ekstrakcja cech produktów

### 4.1. Przedmiot oceny i metryki

Etap deterministyczny korzysta z metadanych, parsera składu, dopasowań słownikowych i wartości domyślnych. LLM otrzymuje tylko cechy nieustalone w tym etapie, wraz z tytułem, opisem i zdjęciami produktu. Kolory są pozostawione LLM. Ocenę reguł i uzupełnień rozdzielono, ponieważ ich pokrycie i mianowniki są różne.

- **Feature accuracy:** liczba dokładnie poprawnych par produkt–cecha podzielona przez liczbę ocenianych par. Listy porównuje się jako zbiory. Dla map składu wymagane są te same materiały i różnica udziału każdego mniejsza niż 0,01 punktu procentowego. Brak wartości jest błędem.
- **Poprawność przypisań:** liczba poprawnych wartości podzielona wyłącznie przez liczbę przypisanych wartości. Dla reguł należy podawać ją razem z pokryciem.
- **Pokrycie:** udział cech, którym przypisano wartość. Techniczne zwrócenie `outside_schema` nie jest poprawnym rozpoznaniem wartości cechy.
- **Label Micro-F1:** łączne TP, FP i FN dla par cecha–etykieta; wartości listowe rozbija się na etykiety. Wzór: F1 = 2TP / (2TP + FP + FN).
- **Macro-F1:** dla każdej cechy liczy się średnie F1 klas występujących w jej anotacjach, następnie zwykłą średnią po cechach. Każda cecha ma równą wagę.
- **Weighted F1:** dla każdej cechy F1 klas waży się liczbą ich wystąpień w anotacjach, następnie oblicza zwykłą średnią po cechach. Nie jest to jedna średnia ważona po całym zbiorze.

Mapy procentowego składu ocenia się przez accuracy i pomija w etykietowym F1; specjalne wartości tekstowe, np. `Unknown`, mogą wejść do F1. `outside_schema` liczy się jako błędna przewidziana etykieta, a brak wartości dodaje FN. Te definicje stosowano jednakowo do porównywanych wariantów; inne sposoby uśredniania F1 dają inne liczby i nie powinny być mieszane w jednej tabeli.

### 4.2. Eksperymenty i wybór konfiguracji

Porównanie modeli wykonano na **220 produktach, po 10 na każdą z 22 kategorii**. Wspólny etap deterministyczny przypisał 923 z 2080 wartości, wszystkie zgodnie z zapisanymi anotacjami. Próbkę dobierano jednak według zgodności z regułami, więc wynik 100% nie jest bezstronną oceną ich skuteczności na całym katalogu. LLM oceniano na pozostałych **1157 wartościach**, z tymi samymi danymi i promptami dla porównywanych konfiguracji.

Temperatura wynosiła 0 dla Flash-Lite, limit odpowiedzi 32768 tokenów obejmował thinking i końcowy JSON. Zbadano trzy poziomy thinking Flash-Lite oraz Flash LOW, każdy przy media resolution LOW i MEDIUM. W tej części nie używano reference.

| Wariant | Accuracy | Macro-F1 | Weighted F1 | Micro-F1 | Koszt USD | Dopuszczalne |
| --- | --- | --- | --- | --- | --- | --- |
| lite_minimal_low | 89,37% | 78,38% | 85,81% | 90,16% | 0,300 | 219/220 |
| lite_minimal_medium | 87,81% | 78,30% | 85,17% | 88,66% | 0,376 | 220/220 |
| lite_low_low | 89,02% | 76,29% | 84,71% | 89,82% | 0,300 | 220/220 |
| lite_low_medium | 89,11% | 81,95% | 87,35% | 89,80% | 0,376 | 220/220 |
| lite_medium_low | 88,68% | 79,35% | 85,68% | 89,62% | 0,490 | 220/220 |
| lite_medium_medium | 88,25% | 78,60% | 85,13% | 89,55% | 0,635 | 219/220 |
| flash_low_low | 91,01% | 83,96% | 89,99% | 91,45% | 0,708 | 220/220 |
| flash_low_medium | 90,92% | 82,82% | 89,23% | 91,63% | 0,893 | 220/220 |

Nazwy wariantów kodują model, thinking i rozdzielczość: `lite_low_medium` oznacza Gemini 3.5 Flash-Lite, thinking LOW, media resolution MEDIUM. `flash_low_low` oznacza Gemini 3.8 Flash, LOW/LOW.

Wybór ograniczono do rodziny Flash-Lite. Przyjęto **`lite_low_medium`**, ponieważ osiągnął najwyższe macro-F1 i weighted F1 w tej rodzinie oraz 220/220 odpowiedzi zgodnych z walidatorem. Względem MINIMAL/LOW miał accuracy niższe o 0,26 punktu procentowego, ale macro-F1 wyższe o 3,57 punktu. Koszt wzrósł z około 0,300 do 0,376 USD za próbkę. Mocniejszy Flash uzyskał wyższą jakość, ale nie został wybrany do przyjętego wariantu końcowego. Wyniki jednej próbki nie dowodzą statystycznie rozstrzygającej przewagi konfiguracji.

Koszty w tabeli są oszacowaniami z otrzymanych metadanych tokenowych, według stawek zapisanych w konfiguracji eksperymentu. Pięć pierwszych prób zakończyło się niepewnym błędem transportu; każdą ponowiono raz za zgodą użytkownika, zachowując historię i scalając odpowiedzi w tych samych wynikach. Końcowo otrzymano 1760/1760 odpowiedzi. Koszt znany wyniósł około **4,077 USD**, a zachowana rezerwa dla prób o nieznanym rozliczeniu **0,599 USD**; nie jest to potwierdzenie kwoty faktury.

Dwie otrzymane odpowiedzi nie przeszły walidacji zależności między polami. Przykładowo model zwrócił kolory `Blue, White`, ale dopisał dla `colors` uzasadnienie w `outside_schema_reasons`, mimo że wartość nie była `outside_schema`. Prompt zakazywał takiej kombinacji, lecz schemat dekodowania jej nie wymuszał. Walidator odrzucił całą odpowiedź i nie przyznał punktów za żądane cechy. Poprawny JSON nie oznacza więc pełnej zgodności reguł biznesowych.

### 4.3. Wpływ przykładów reference

Dla tego samego `lite_low_medium` wykonano oddzielny przebieg z dwiema referencjami na produkt. Referencje pochodziły z banku 440 innych produktów, bez pokrycia z testowanymi 220. Dobierano dwa różne przykłady tej samej kategorii i płci według podobieństwa obrazu i tekstu.

| Konfiguracja | Accuracy | Koszt LLM USD | Dopuszczalne |
| --- | --- | --- | --- |
| LOW/MEDIUM, bez reference | 89,11% | 0,376 | 220/220 |
| LOW/MEDIUM, z reference | 87,81% | 0,533 | 219/220 |

W tym porównaniu reference obniżyło accuracy o 1,30 punktu procentowego i zwiększyło koszt. Z tego powodu wariant końcowy nie korzysta z reference. Nie wynika z tego, że przykłady są nieskuteczne dla każdego modelu i doboru banku. Przygotowanie pełnego eksportu embeddingów 660 produktów miało oddzielnie raportowany koszt około 0,0823 USD, nieuwzględniony w tabeli kosztu LLM.

### 4.4. Dobór próby końcowej

Przygotowano nowe **220 produktów, po 10 na kategorię**, bez wspólnych ID z poprzednimi 220 produktami eksperymentalnymi oraz 440 referencjami. Początkowe losowanie używało seeda 42, posortowanych kategorii i identyfikatorów oraz surowych części train i validation FashionGen. Wymagano istniejących zdjęć.

Na prośbę zespołu próbkę następnie ograniczono do produktów mogących przejść do fazy LLM. Wymieniono 46 produktów: 29 miało w pierwotnych anotacjach wartość `outside_schema`, a 17 dodatkowych nie przechodziło parsera składu głównego. Część pierwotnych oznaczeń wynikała ze zbyt dosłownego traktowania nazw materiałów zamiast rodzin stosowanych w systemie. Zamienniki losowano z seedem 43 w tych samych kategoriach, z jasnym składem jednego materiału 100%, wykluczając całą poprzednią próbkę. Lista wymian i przyczyny są w manifeście.

Ostatecznie 220/220 produktów przechodzi warunki dopuszczenia: obsługiwany skład główny, płeć i niepusta marka. Nie oznacza to zgodności wszystkich pozostałych reguł. Ta próba mierzy jakość ekstrakcji na produktach z obsługiwanym składem; nie mierzy ogólnego odsetka odrzuceń katalogu ani bezstronnej jakości parsera materiałów.

Anotacje przygotował asystent na podstawie tytułu, opisu, surowego składu i dwóch widoków produktu. Nie wykorzystywano predykcji reguł ani LLM do przypisywania oczekiwanych cech. Parser materiałów służył jedynie kontroli dopuszczenia i doborowi zamienników. Anotacje mają `user_verified: false`; nie są niezależnie zatwierdzonym ground truth. Notatki zapisują przypadki niejednoznaczne. Wszystkie 2080 wartości ustalono przed końcowym wywołaniem ekstraktora i nie poprawiano ich pod otrzymane predykcje.

### 4.5. Wyniki końcowe

Etap deterministyczny przypisał **931 z 2080 wartości** (pokrycie **44,76%**), z czego **911 było zgodnych z anotacjami**: poprawność przypisań **97,85%**. Spośród samych dopasowań słownikowych zgodnych było **376/384, czyli 97,92%**. Nie należy utożsamiać tego wyniku z całym etapem obejmującym także metadane, parser składu i wartości domyślne.

| Źródło przypisania regułowego | Przypisane | Zgodne z anotacją |
| --- | --- | --- |
| Kolumna źródłowa | 240 | 237 |
| Parser składu | 236 | 236 |
| Dopasowanie keywordów | 384 | 376 |
| Wartość domyślna | 71 | 62 |
| Razem | 931 | 911 |

LLM uzupełniał pozostałe **1149 wartości**. Zachowano wcześniejsze przypisania, również gdy były błędne; model nie dostawał zadania ich poprawiania.

| Etap | Zgodne / oceniane | Accuracy | Macro-F1 | Weighted F1 | Micro-F1 |
| --- | --- | --- | --- | --- | --- |
| LLM: cechy brakujące po regułach | 982/1149 | 85,47% | 76,78% | 85,82% | 86,19% |
| Reguły i LLM łącznie | 1893/2080 | 91,01% | 81,46% | 88,85% | 90,28% |

Koszt końcowego przebiegu wyniósł **0,374431 USD** według zużycia tokenów: 1 068 853 tokeny wejścia, 21 510 tokenów odpowiedzi i 0 raportowanych tokenów thinking. Ustawienie thinking pozostało LOW; brak naliczonych tokenów thinking nie oznacza zmiany konfiguracji. Stawki przyjęte w zapisie to 0,30 USD za milion tokenów wejścia i 2,50 USD za milion tokenów wyjścia, z uwzględnieniem thinkingu.

Odebrano **220/220 odpowiedzi**, wszystkie przeszły walidację, bez ponowień i błędów połączenia. W 218 produktach otrzymano komplet cech. Dwa pozostałe mają po jednej wartości `outside_schema`, więc końcowo przypisano 2078/2080 wartości (99,90%). Poprawność strukturalna odpowiedzi nie gwarantuje ani kompletności wartości, ani zgodności z anotacją. Wynik LLM i wynik łączny mają inne mianowniki i nie powinny być bezpośrednio utożsamiane.

### 4.6. Przegląd rozbieżności

| Przykład | Rozbieżność | Wniosek |
| --- | --- | --- |
| Wartości domyślne fit | W dziewięciu przypisaniach wartości domyślne nie zgadzały się z anotacją; część ubrań oznaczonych jako Oversized otrzymała Regular. | Domyślna etykieta zapewnia pokrycie, ale nie potwierdza poprawności rozpoznania. |
| Produkt 2269067: konstrukcja spódnicy | Anotacja: Asymmetric i Ruffled; reguły: tylko Asymmetric. | W cechach wielowartościowych częściowo trafne przypisanie nadal obniża feature accuracy. |
| Produkt 101424: długość topu | Anotacja: Regular; LLM: Cropped. | Granice długości na stylizowanym zdjęciu mogą być niejednoznaczne. To rozbieżność z anotacją, nie niezależnie potwierdzony błąd modelu. |
| Produkt 2154997: srebrna kurtka | Anotacja koloru: Grey; LLM: outside_schema. | Metaliczne wykończenie jest trudnym przypadkiem taksonomii kolorów mimo zgodności formatu odpowiedzi. |

Wyniki należy interpretować jako zgodność z zapisanymi ocenami asystenta. Przy spornej długości, fasonie lub granicy wielkości grafiki błędna może być również anotacja. Bez niezależnej rewizji nie należy przedstawiać 91,01% jako bezwzględnej dokładności na dowolnym katalogu odzieży.

## 5. Parsowanie zapytań

### 5.1. Zadanie i metryki

Parser zwraca kategorię, filtry wyrażalne przez schemat oraz residual: fragmenty potrzeb użytkownika, których nie zapisano w filtrach. Ocenia się zarówno poprawność znaczenia, jak i dopuszczalność odpowiedzi.

Accuracy kategorii to odsetek zgodnych kategorii, włącznie z brakiem kategorii. Dokładna zgodność filtrów wymaga poprawnej kategorii i równości kanonicznych zbiorów klauzul. Kolejność filtrów i ich wartości nie ma znaczenia; normalizowane są m.in. nazwy marek i równoważne operatory dla list jednoelementowych. Klauzulowe precision, recall i F1 liczą trafne, nadmiarowe i brakujące filtry. Nie są to te same jednostki oceny co pary produkt–cecha w rozdziale 4.

Residual oceniany jest jako zbiór znormalizowanych fraz. Normalizacja obejmuje wielkość liter, Unicode i interpunkcję, ale nie jest niezależnym sędzią semantycznym: parafrazy mogą zostać ocenione jako rozbieżne. F1 residualu operuje na frazach, a nie pojedynczych słowach. Pełna zgodność zapytania wymaga jednocześnie zgodności kategorii, filtrów i zbioru residualu. Czas jest sumą czasów etapów API; nie obejmuje rankingu, serwera ani renderowania interfejsu.

### 5.2. Eksperyment porównawczy

Zapisany eksperyment obejmuje **50 zapytań, seed 42**, ze wszystkich 22 kategorii oraz jedno bez pasującej kategorii. Rozkład: cztery T-shirts, po trzy Skirts, Dresses i Tank tops & Camisoles, po dwa w pozostałych 18 kategoriach. Języki: 47 EN, 2 PL, 1 ES. Źródła: 26 Amazon ESCI, 23 syntetyczne, 1 inspirowane ESCI.

- `full_*`: Jev wyznacza kategorię, następnie jeden model wyznacza wszystkie filtry i residual dla tej kategorii.
- `split_*`: Jev wyznacza kategorię i cechy zamknięte, a Qwen lub GPT-OSS uzupełnia część otwartą i residual.
- `single_*`: Qwen lub GPT-OSS otrzymuje definicje wszystkich kategorii i w jednym wywołaniu ustala kategorię, filtry i residual.

| Wariant | Filtry exact | F1 filtrów | F1 residualu | Całe zapytanie exact | Koszt USD | Dopuszczalne |
| --- | --- | --- | --- | --- | --- | --- |
| full_qwen | 94,0% | 98,2% | 86,5% | 86,0% | 0,092 | 50/50 |
| full_gpt_oss | 84,0% | 93,5% | 73,2% | 66,0% | 0,079 | 50/50 |
| full_gemini | 86,0% | 94,6% | 82,1% | 74,0% | 0,106 | 50/50 |
| split_qwen | 84,0% | 94,7% | 83,8% | 74,0% | 0,090 | 50/50 |
| split_gpt_oss | 82,0% | 94,1% | 74,7% | 66,0% | 0,086 | 50/50 |
| single_qwen | 90,0% | 95,9% | 90,1% | 84,0% | 0,491 | 49/50 |
| single_gpt_oss | 82,0% | 91,1% | 70,1% | 64,0% | 0,397 | 50/50 |

Wszystkie warianty miały w tej próbie 98% accuracy kategorii. Wybrano **`full_qwen`**, czyli Jev 1.14 do kategorii i Qwen 3.8 27B przez Cerebras do filtrów oraz residualu. Miał najwyższe F1 filtrów i dokładną zgodność całego zapytania w tej próbie. `single_qwen` miał wyższe F1 residualu, ale niższą zgodność filtrów, jedną niedopuszczalną odpowiedź i około 5,3 raza większy zapisany koszt. Nie wybrano więc wariantu na podstawie pojedynczej metryki ani samej ceny.

### 5.3. Zbiór końcowy i konfiguracja

Nową próbkę **100 zapytań** wylosowano z istniejącej puli 1535 zapytań z seedem 42, wykluczając poprzednie 50. To losowanie warstwowe z rozdziałem miejsc zależnym od liczebności kategorii w puli, a nie równy przydział na kategorię. Poniżej podano rzeczywisty rozkład:

| Kategoria | Liczba zapytań |
| --- | --- |
| Blouses | 4 |
| Bodysuits | 5 |
| Bombers | 3 |
| Cardigans | 3 |
| Cargo Pants | 3 |
| Classic Coats | 4 |
| Dresses | 6 |
| Hoodies & Zipups | 3 |
| Jackets | 4 |
| Jeans | 4 |
| Knit Sweaters | 3 |
| Polos | 6 |
| Shirts | 4 |
| Shorts | 4 |
| Skirts | 6 |
| Sweatpants & Lounge Pants | 4 |
| Sweatshirts | 4 |
| T-shirts | 12 |
| Tank tops & Camisoles | 6 |
| Trench Coats | 3 |
| Trousers | 4 |
| Vests | 3 |
| Bez pasującej kategorii | 2 |

Próbka zawiera 91 zapytań EN, 5 PL i 4 ES. Źródła to 54 zapytania Amazon ESCI, 43 syntetyczne i 3 inspirowane ESCI. Zapisano stabilne ID tekstowe, sprawdzono brak duplikatów, brak pokrycia z poprzednimi 50 i przykładami few-shot. Skrypt wykluczeń normalizuje Unicode NFC, wielkość liter i odstępy; nie wykrywa parafraz. Kontrola few-shot używa dodatkowo normalizacji interpunkcji.

Oczekiwane kategorie, filtry i residual pochodzą z wcześniejszej puli. Nowa próbka jest rozłączna tekstowo z poprzednią, ale nie jest nowo napisanym, w pełni niezależnym zbiorem odseparowanym od historii rozwoju parsera. Nie poprawiano promptów ani oczekiwanych odpowiedzi po obejrzeniu wyniku tej ewaluacji.

Użyto fizycznej kopii `full_qwen` w `evaluation/query_parsing/`. Jev 1.14 klasyfikował kategorię; Qwen 3.8 27B miał temperaturę 0 i `reasoning_effort: none`. Skopiowany klient ewaluacji ma limit odpowiedzi 2048 tokenów. Katalog cech, prompty klasyfikacji i ekstrakcji porównano ze źródłem przed wykonaniem. Nie należy utożsamiać tego zamrożonego przebiegu z dowolną później zmienioną wersją parsera produkcyjnego.

### 5.4. Wyniki końcowe

| Miara | Wynik |
| --- | --- |
| Poprawna kategoria | 100/100 (100%) |
| Dokładny komplet filtrów | 94/100 (94%) |
| Precision filtrów | 96,5% |
| Recall filtrów | 98,2% |
| F1 filtrów | 97,3% |
| Poprawny zbiór residualu | 95/100 (95%) |
| F1 residualu | 93,2% |
| Cała odpowiedź zgodna | 90/100 (90%) |
| Odpowiedzi dopuszczalne | 100/100 (100%) |
| Średni czas parsera | 0,8074 s |
| Mediana czasu parsera | 0,8065 s |
| p95 czasu parsera | 1,0809 s |
| Zapytania poniżej 1 s | 89/100 (89%) |
| Koszt zapytań | 0,187063 USD |

Jev obsłużył 100 zapytań. Dla 98 rozpoznanych kategorii wykonano ekstrakcję Qwenem; dwa zapytania spoza katalogu zakończyły się po klasyfikacji. Koszt nie obejmuje rozgrzewki klientów. W filtrach odnotowano 164 trafne klauzule, 6 nadmiarowych i 3 brakujące. W residualu: 55 trafnych fraz, 4 nadmiarowe i 4 brakujące. Sześć rozbieżnych kompletów filtrów i pięć rozbieżnych zbiorów residualu częściowo dotyczy tych samych zapytań, dlatego pełna zgodność wynosi 90%, a nie różnicę sum tych liczb od 100%.

### 5.5. Przegląd rozbieżności

| Zapytanie | Rozbieżność z odpowiedzią wzorcową | Interpretacja |
| --- | --- | --- |
| denim pencil skirt | Model dodał Cotton i Fitted, podczas gdy wzorzec pozostawiał denim i pencil w residualu. | Zbyt dalekie wyprowadzanie filtrów z fraz, które wzorzec pozostawia do dalszego przetwarzania. |
| plain tunic t shirts for women | W odpowiedzi zabrakło filtra Longline. | Niepełne odwzorowanie szczegółu z zapytania na obsługiwaną cechę. |
| black leather shorts with a zip fly | Filtry były zgodne, ale model pozostawił dodatkowo with a zip fly w residualu. | Nadmiarowy residual mimo poprawnego zestawu filtrów. |
| green trench coat with roomy pockets, up to $85 | Wzorzec zawierał with roomy pockets, model roomy pockets. | Tekstowa metryka fraz może karać drobną zmianę formy przy podobnym znaczeniu. |

Podane przykłady nie są dodatkowymi testami jakości modelu; pochodzą z jednego zakończonego przebiegu. Poprawna kategoria w 100 przypadkach nie oznacza gwarancji jej rozpoznania dla każdego przyszłego zapytania. Mała liczba przykładów PL i ES nie pozwala oddzielnie ocenić jakości obsługi tych języków. Nie wyznaczano również wiarygodnych wyników per kategoria na podstawie 3-12 przykładów.

## 6. Wnioski i ograniczenia

Testy kodu potwierdziły poprawność 133 zaimplementowanych metod testowych, w tym operacji I/O i scenariuszy integracyjnych. Wykryto i naprawiono eksport PNG o zerowych wymiarach. Nie jest to dowód braku innych usterek ani pełnego pokrycia wszystkich ścieżek aplikacji.

Dla ekstrakcji cech wybrano Flash-Lite LOW/MEDIUM bez reference jako kompromis macro-F1, weighted F1, dopuszczalności i kosztu. Końcowa zgodność całego procesu z anotacjami wyniosła 91,01%; model oceniany tylko na brakujących cechach uzyskał 85,47%. Warunki doboru danych oraz brak niezależnej ludzkiej rewizji ograniczają uogólnienie tych wyników.

Dla parsera wybrano `full_qwen`. Końcowa dokładna zgodność całej odpowiedzi wyniosła 90%, F1 filtrów 97,3%, a residualu 93,2%. Mediana czasu wyniosła około 0,81 s, przy koszcie około 0,00187 USD na zapytanie. Wniosek dotyczy użytej próbki i konfiguracji, a nie całej interakcji użytkownika z wyszukiwarką.

Eksperymenty obrazowe uzasadniają przyjęty proces prezentacji, ale wizualne raporty bez niezależnych anotacji nie stanowią ilościowego dowodu zachowania każdego detalu ubrania. Nie raportowano badań użyteczności ani nie wyprowadzano ich wyników z accuracy czy F1 modeli.

## 7. Materiały źródłowe i odtwarzalność

Źródła kodu i wyników są identyfikowane przez commit `57a64032` (branch `tests`). W poniższych odnośnikach użyto identyfikatora commita, aby późniejsze zmiany brancha nie zmieniały znaczenia tabel.

1. [Runner i instrukcja testów](https://github.com/JakubRybak/inzynierka/blob/57a6403290/run_tests.py); załączony [raport wykonanego zestawu](04_test_results.json).
2. [Porównanie powiększania zdjęć](https://github.com/JakubRybak/inzynierka/blob/57a6403290/experiments/image_processing/enhancement/README.md), [pomiar masek](https://github.com/JakubRybak/inzynierka/blob/57a6403290/experiments/image_processing/background/timings.json) i [porównanie odcieni tła](https://github.com/JakubRybak/inzynierka/blob/57a6403290/experiments/image_processing/background_color/report.html).
3. [Eksperymenty feature extraction](https://github.com/JakubRybak/inzynierka/blob/57a6403290/experiments/feature_extraction/README.md), wyniki [bez reference](https://github.com/JakubRybak/inzynierka/blob/57a6403290/experiments/feature_extraction/llm/results/no_references/summary.json) i [z reference](https://github.com/JakubRybak/inzynierka/blob/57a6403290/experiments/feature_extraction/llm/results/with_references/summary.json).
4. [Końcowa ewaluacja feature extraction](https://github.com/JakubRybak/inzynierka/blob/57a6403290/evaluation/feature_extraction/README.md), [wyniki](https://github.com/JakubRybak/inzynierka/blob/57a6403290/evaluation/feature_extraction/results/lite_low_medium/summary.json), [dobór próby](https://github.com/JakubRybak/inzynierka/blob/57a6403290/evaluation/feature_extraction/dataset/selection_manifest.json) i [notatki anotacji](https://github.com/JakubRybak/inzynierka/blob/57a6403290/evaluation/feature_extraction/dataset/review_notes.md).
5. [Eksperyment query parsing: 50 zapytań](https://github.com/JakubRybak/inzynierka/blob/57a6403290/experiments/query_parsing/benchmark/results/benchmark_50_seed42.json).
6. [Końcowa ewaluacja query parsing](https://github.com/JakubRybak/inzynierka/blob/57a6403290/evaluation/query_parsing/README.md), [wyniki](https://github.com/JakubRybak/inzynierka/blob/57a6403290/evaluation/query_parsing/results/evaluation_100.json) i [manifest próby](https://github.com/JakubRybak/inzynierka/blob/57a6403290/evaluation/query_parsing/test_100_seed42.manifest.json).

F1 wariantów z rozdziału 4.2 przeliczono lokalnie z zapisanych plików `products.json`, tą samą implementacją `evaluation/feature_extraction/metrics.py` co w ewaluacji końcowej. Nie wykonywano dodatkowych zapytań API przy przygotowywaniu dokumentu. Czasy i koszty pochodzą z zapisanych przebiegów, a nie z nowych pomiarów cen lub gwarancji wydajności środowiska.

---

**Podpis promotora:** ............................................ **Data:** ................
