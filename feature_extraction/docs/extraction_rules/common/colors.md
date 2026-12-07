# `colors`

Kolory przypisuje wyłącznie LLM na podstawie tekstu i wszystkich zdjęć produktu.
Etap reguł pozostawia tę cechę jako `undefined`, także gdy nazwa produktu zawiera kolor.
Instrukcje i definicje rodzin kolorów znajdują się w `feature_extraction/llm/prompts/common.json`,
a dopuszczalne wartości i ograniczenia listy w `feature_extraction/schema/common.yaml`.

Model zwraca jedną lub dwie rodziny kolorów albo samo `Multicolor`.
Dla jednokolorowej bazy pomija dodatkowe kolory niewielkiego, lokalnego logo,
napisu lub grafiki. Uwzględnia duże nadruki, wzory powtarzające się na powierzchni
ubrania i kontrastowe panele materiału. Po zastosowaniu tych reguł więcej niż
dwie rodziny kolorów oznaczają `Multicolor`. Kolory nie są porządkowane według dominacji.
Oświetlenie, skóra, tło i osobne elementy stylizacji są pomijane.

Wcześniejsze wyniki mogły zawierać kolory z keywordów. Nowy przebieg wymaga nowej
nazwy uruchomienia, ponieważ pipeline sprawdza zgodność kodu i konfiguracji z zapisanym
stanem. Historyczne wyniki zachowują swoje rzeczywiste pochodzenie.
