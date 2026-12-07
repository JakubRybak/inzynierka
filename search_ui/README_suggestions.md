# Search bar suggestions

While a query is typed in the search bar (Clean and Parsed views), the page suggests ways to finish it. The
suggestions are in English and come with no API call: every keystroke is answered from data held in memory, in about
a millisecond. Every suggestion starts with exactly what was typed and finishes it. Three sources feed them:

1. **Real shopper queries**: the most searched clothing queries of Amazon US (AmazonQAC) that start with the typed
   text, left out when the catalog would find nothing for them.
2. **A word model of those queries**: where few shopper queries start with the text, it finishes the word being
   typed or adds the next one ("jeans for wint" → "jeans for winter").
3. **The catalog**: categories, brands, feature values (colour, length, sleeves…), occasions, styles, seasons and
   product details, written as shoppers write them and only where the catalog has such products.

A typo is corrected first, and a chosen suggestion is searched with its parse, without the parser. This is the state
of 2026-12-07. The code is `core/suggest.py` and `core/shopper_queries.py`, the data is built by
`offline/amazonqac.py`, the evaluation is `evaluation/suggestions/evaluate_suggestions.py`.

```mermaid
flowchart LR
  subgraph offline["Offline, once"]
    A["AmazonQAC on Hugging Face<br/>395.6 M searches, Sept 2023"] -->|"extract: 2 columns,<br/>clothing terms"| B["data/amazonqac/<br/>2.7 M unique terms"]
    B -->|"build: clean, merge,<br/>at least 10 searches"| C["shopper_queries.parquet<br/>116,856 queries"]
    B -->|"build: count words"| D["shopper_words.parquet<br/>33,664 words"]
  end
  subgraph start["At server start, 1.6 s"]
    C --> E["QueryIndex<br/>+ WordModel"]
    D --> F["word counts<br/>for typos"]
    G["catalog index, facets,<br/>phrase bank, concepts, details"] --> H["Suggester"]
    E --> H
    F --> H
  end
  subgraph key["Every keystroke, ~1 ms"]
    I["/api/suggest?q=…"] --> H
    H --> J["8 suggestions:<br/>text, label, parse"]
  end
```

## Where the shopper queries come from

**AmazonQAC** (Everaert, Patki, Zheng and Potts, "AmazonQAC: A Large-Scale, Naturalistic Query Autocomplete
Dataset", EMNLP 2024 Industry Track, [arXiv:2411.04129](https://arxiv.org/abs/2411.04129)) holds the autocomplete
logs of Amazon US search: 395,550,004 searches of September 2023, 39.6 million unique queries, each with the prefixes
the shopper actually typed and `popularity`, how many times the query was searched. A query is in the set only when it
was searched at least 4 times in at least 4 sessions, and personal data was removed. Its test set holds 20,000 later
searches (1–14 October 2023), each with the prefix typed when the suggestions were shown and the search the shopper
ended with. It is shared on Hugging Face (`amazon/AmazonQAC`) under the Community Data License Agreement – Permissive
2.0, which allows using, changing and sharing the data with the licence text attached
(`suggestion_data/shopper_queries.LICENSE.txt`). It was chosen over the alternatives because it is the only public set
with real queries, how often each was searched and the typed prefixes: Amazon ESCI has about 5.7 thousand clothing
queries and no counts, ORCAS has no counts and allows only non-commercial research, the AOL log was withdrawn after
its users were identified.

**Extraction** (`python search_ui/offline/amazonqac.py extract --files 20`): only the columns `final_search_term`
and `popularity` of the 20 training files (59 GB in all) are read, over HTTP, row group by row group. A term is kept
when it names one of the 22 categories by the category words of `suggest.py` ("dress", "t-shirt", "tee", "cargo
pants", "trench"…), with its highest popularity in the file. The result, 2,700,244 unique clothing terms, is in
`search_ui/data/amazonqac/` (171 MB, not in git).

**Cleaning** (`python search_ui/offline/amazonqac.py build`, `clean()`): each term goes through these rules in order.

| Rule | Example | Terms dropped |
| --- | --- | ---: |
| prices in Amazon dollars and ages | "dresses under 50 dollars", "dress for 10 year old", "sweaters for women over 50" | 17,695 |
| sizes are cut from the text (not a drop) | "black dress size 12" → "black dress", "xl", "4t", "2x" | – |
| no category left after the cut | | 11,763 |
| fit groups and children (`bank.UNSATISFIABLE`) | "plus size", "petite", "maternity", "girls", "toddler" | 479,268 |
| products outside the 22 categories (`OTHER_PRODUCTS`) | shoes, socks, bags, swimwear, pyjamas, costumes, sets, "lab coat", "dress up" | 287,045 |
| a word the search does not know | brands, bands and characters the catalog lacks | 765,647 |

The words the search knows (`known_words()`) are those of the product names, descriptions, compositions and brands,
of the phrase bank, of the feature values, category words and their aliases, of the detail names and of the concept
names. Singular and plural forms of one query ("dress for women", "dresses for women") are then merged under the
most searched one and their popularity summed (`shopper_queries.merge_key`): 1,138,826 queries become 920,209. Only
those searched at least 10 times are kept (`MIN_POPULARITY`): **116,856 queries** in
`suggestion_data/shopper_queries.parquet` (1.4 MB). The most searched are "dresses" (66,663), "homecoming dresses",
"fall dresses", "white dress" and "wedding guest dresses for women". Ties are broken by the text, so a rebuild gives
the same file.

**Word counts.** The same build counts, over every extracted term before any rule, how many searches have each word:
82,367 words, of which the 33,664 found in at least 10 searches are kept in `suggestion_data/shopper_words.parquet`
(344 KB). They tell a typo from a word the catalog lacks (see Typos).

Two caveats. The popularity is a one-month sample of 2023, a relative measure rather than today's demand. Amazon is a
mass market and SSENSE a luxury one: designer brands are rarely searched on Amazon, so brand suggestions come from the
catalog, not from the shopper queries.

## What happens on every keystroke

`Suggester.__call__(text)` returns at most `LIMIT` = 8 suggestions. The steps below use the constants at the top of
`suggest.py`.

### 1. Reading the text

The text is split into lower-case words (`words()`): a hyphen splits words ("t-shirt" → "t shirt"), apostrophes
are dropped ("women's" → "womens") and so are the dots of an abbreviation ("A.P.C." → "apc"). A trailing space
matters: "dress" is a word still being typed, which a suggestion may finish ("dresses for women"); "dress " is a
finished word, after which a suggestion adds words.

`read()` then reads the words the way the suggestions understand them: the longest category word (so "dress shirt"
is a shirt), feature values of that category and their aliases ("womens", "ladies" → for women; "long sleeved" →
long sleeve), brands, English phrases of the phrase bank, concept names and detail names. Each word is either
understood or not; a word not understood is never dropped from the text.

### 2. Shopper queries: the most popular completion

`QueryIndex` keeps the shopper queries sorted. The queries that start with the typed text form one range of that list,
found by binary search; the most searched of them come first (most popular completion, the standard method of query
autocomplete). This takes about 0.1 ms. A query is left out when the search would find nothing for it in this
catalog (`Suggester.empty`): it asks for a feature value none of the products of its category has, or for filters no
product meets together. "cargo pants women" is left out because every cargo pant of the catalog is for men, "orange
shirt" because no shirt is only orange. Up to `REAL_FIRST` = 5 shopper queries come first:

- "wedding gu" → "wedding guest dresses for women", "wedding guest dresses", "wedding guest dress fall"…
- "cargo pants w" → "cargo pants with pockets", "cargo pants with chain", "cargo pants with zipper pockets"…

### 3. The word model: texts few shoppers typed

When fewer than 5 shopper queries start with the text, `WordModel` finishes it. It counts which word follows which
in the shopper queries, each query weighted by how often it was searched, at three levels mixed with fixed weights:

| Level | Weight | Size |
| --- | ---: | ---: |
| after the last two words, in queries of the same category | 0.6 | 103,291 word triples |
| after the last word, in all queries | 0.3 | 52,948 word pairs |
| the word on its own | 0.1 | 3,350 words |

The model finishes the word being typed, or after a space gives the next word. A word is offered only when it follows
the last typed word in at least `EVIDENCE` = 30 searches, or the last two words in a query of the category. A word that
nearly always comes with the next one takes it along ("polka" → "polka dot", `follower`). A completion must name a
product and must not lead to no results, and up to `GENERATED_FIRST` = 2 of them come next, labelled "completion":

- "jeans for wint" → "jeans for winter"
- "polo for go" → "polo for golf", "polo for going out"

This is the idea of synthetic suggestions for rare prefixes (Mitra and Craswell 2015), with an n-gram model like
Lucene's FreeTextSuggester, used only where the shopper queries run out.

### 4. Suggestions built from the catalog

`structured()` builds suggestions from what the catalog has, in one of two modes.

**While a word is typed**, it finishes that word where it is, with up to `TAIL_WORDS` = 3 words before it: a category
("silk dr" → "silk dress shirt", "silk dress pants"), a brand after `BRAND_CHARS` = 3 letters ("acn" → "Acne Studios
dress", "Acne Studios coat"), a feature value, an occasion, style or season, or a detail. Before a category is typed,
the categories whose name the word begins are suggested, those that fit the words typed so far first. Words not
understood stay ("taylor swift sh" → "taylor swift shirt").

**After a space**, it adds a phrase that reads well after the product word: a colour or material with "in", who it is
for with "for", sleeves, neckline or hood with "with", an occasion or season with "for", a detail with "with". Lengths,
styles and the like go only before the product word, so they are not added here.

- "black dress " → "black dress for wedding", "black dress for prom" (occasion), "black dress with sequin" (detail),
  after the shopper queries
- "linen shirt for " → "linen shirt for work" (occasion), "linen shirt for fall", "linen shirt for hot weather" (season)
- "dress for my sister " → "dress for my sister in black" (colour), "with long sleeves" (sleeves), "in silk"
  (material), "with sequin" (detail)

**After a negation word** ("without", "no", "with no"), or once 5 letters of "without" are typed, only details
follow, as the ranking reads a negated phrase of the residual (`bank.NEGATION`):

- "dress without " and "dress witho" → "dress without pockets", "dress without rib knit", "dress without pleats":
  details that `NEGATED_SHARE` = 10% to `NEGATED_MAX` = 80% of the dresses have, so that leaving one out changes the
  results and leaves enough ("jeans without denim" is not suggested); the most often asked for first
- "dress without la" → "dress without lace", "dress without lace trim": while the detail is typed, any detail some
  dress has
- "dress without lace " → "dress without lace for wedding", "dress without lace in black": a negated detail is read
  like any phrase, it goes into the residual as written ("without lace") and is not suggested again

The word model adds nothing after a negation word (it wrote "dress with no you"), and the phrases after a space are
not added to a negation word left on its own ("dress without for wedding").

Every catalog suggestion is checked against the products of its category:

| What | Suggested when |
| --- | --- |
| a feature value | the filters of the search (`conditions.py`) keep at least one product, `GENERAL_MIN` = 3 after a space, and not all of them (a filter that changes nothing is not suggested) |
| an occasion, style or season | at least `CONCEPT_MIN` = 10 of the candidates score `CONCEPT_SCORE` = 7 or more on its concept |
| a detail | at least `DETAIL_MIN` = 3 of the candidates have it (`ranking/data/product_details.parquet`) |
| a detail after a negation word | some candidates have it and some do not; before it is typed, 10% to 80% of them have it and at least 3 |
| a category after typed details or concepts | enough of its products have them ("lace dr" is finished as "lace dress" only if enough dresses have lace) |

They are ranked by how often shoppers ask for the phrase in queries of the category (the shopper queries, weighted
by popularity), then by the number of matching products. At most `MAX_BRANDS` = 2 brands; after a space at most
`MAX_PER_KIND` = 2 of one kind, and a phrase shoppers never ask for only while fewer than half of the list is filled.

### 5. Putting them together

`combined()` fills the list in this order: up to 5 shopper queries; up to 2 word-model completions, only when fewer
than 5 shopper queries were found; the catalog suggestions; then the remaining shopper queries and completions. Every
suggestion must start with the typed words, the last one maybe begun (`extends`). One suggestion is kept per query
however it is written (`same_query`): stop words, plural endings, word order and the ways of writing who it is for
aside, so "leather jacket women" and "leather jacket woman" are not both shown.

### 6. Typos

In AmazonQAC 38% of the typing sequences are not a straight run of letters, mostly because of typos. A word of 4 or
more letters that the search does not know is corrected (`corrected`, `closest`) to the most searched known word one
edit away (two from 7 letters), counting a swap of two letters as one edit (optimal string alignment distance) and
keeping the first letter as typed. A word still being typed is corrected to the beginning of a known word.

Not every unknown word is a typo: "swift" in "taylor swift shirt" is one edit from "shift". The word counts decide:
how often shoppers search the typed word against the word it would become.

| Typed | Searches | Correction | Searches | Share | Read as |
| --- | ---: | --- | ---: | ---: | --- |
| blakc | 95 | black | 1,035,761 | 0.009% | a typo |
| womwn | 215 | women | 3,803,720 | 0.006% | a typo |
| womans | 15,656 | womens | 1,090,194 | 1.4% | a typo, as shoppers searched the corrected text |
| stove | 66 | stone | 3,205 | 2.1% | a word ("stove pipe pants"), no shopper query backs "stone pipe" |
| swift | 43,161 | shift | 7,297 | 591% | a word |
| columbia | 55,341 | colombian | 1,107 | 4,999% | a word (a brand) |

Under `TYPO_SHARE` = 0.1% a word is a typo; under `MAYBE_SHARE` = 5% it is one when shopper queries start with the
corrected text; above that it is a word of its own and stays. The suggestions of the corrected text then come first,
those of the text as typed after them:

- "blakc dres" → "black dress", "black dress pants women"…
- "womwn pink dress wirh " → "women pink dress with sleeves", "women pink dress with lace"…
- "taylor swift sh" → "taylor swift shirt", "taylor swift shorts" (no correction)

### 7. What a suggestion carries

Each suggestion is `{text, label, count, parse}`. `label` tells where it comes from: "popular" (a shopper query),
"completion" (the word model), or for a catalog suggestion its kind: "category", "brand", "colour", "material",
"sleeves", "for", "occasion", "season", "style", "detail"… When every word of the suggestion is understood, `parse` is
its query as the parser would return it (category, filters, residual), for example "black dress" →
`{"category": "Dresses", "filters": [{"feature": "colors", "operator": "equals_set", "values": ["Black"]}],
"residual": []}`. `count`, the number of matching products, is given only when the query has no occasion, style or
detail, which only reorder the results; the page does not show it.

## On the page

- `GET /api/suggest?q=…` (`server.py`) answers with `{"suggestions": [...]}`; the text is cut to 200 characters and a
  trailing space is kept. The suggester is built once when the server starts (`Suggester.from_engine`, 1.6 s).
- `static/index.html` asks 60 ms after the last keystroke and drops an answer that comes after a newer one or after the
  text changed. The list shows the added words in bold and the label on the right.
- Arrow keys move through the list, Enter chooses, Escape or leaving the bar hides it; Enter with nothing chosen
  searches what is typed.
- They are on by default; the Suggest switch of the Dev view turns them off and on, and when off the address keeps
  `?suggest=off`, so a reload keeps them off.
- A chosen suggestion with a parse is searched with that parse, without the parser: that saves the parser's call (on
  the parser benchmark of 2026-12-04 a median of 0.86 s and about $0.0018 per query) and the search understands it as
  the suggestion meant it. The Parsed view shows the parse.

## Evaluation

The AmazonQAC test set gives real pairs of a typed prefix and the search the shopper ended with, later than the
September searches the shopper queries come from. Its searches go through the same cleaning as the shopper queries:
1,013 of the 20,000 name one of the 22 categories and pass, and 755 of them use only words the search knows
("answerable"). They are split in two halves by a hash of the query id: dev (518) for every choice of rule and
constant, test (495) to report. A suggestion is right when it is the shopper's search, plural endings and stop words
aside (the order of the words counts). Metrics over the 8 suggestions: success (the right search is among them),
MRR (1/rank of the right one, 0 when missing) and any (the share of prefixes with at least one suggestion). Three
ways are compared: the catalog alone, the shopper queries alone, and both as the search bar runs them.

Test (495 prefixes), success / MRR / any:

| Prefixes | n | Catalog | Shopper queries | Search bar |
| --- | ---: | ---: | ---: | ---: |
| all | 495 | 14.7% / 0.126 / 52% | 24.8% / 0.164 / 66% | **32.1% / 0.225 / 85%** |
| answerable | 369 | 16.5% / 0.148 / 53% | 33.3% / 0.220 / 77% | 39.3% / 0.274 / 91% |
| the search is a shopper query | 274 | 20.1% / 0.177 / 54% | 44.9% / 0.296 / 84% | 49.3% / 0.339 / 93% |
| the search is not one | 221 | 8.1% / 0.063 / 49% | 0.0% / 0.000 / 44% | 10.9% / 0.084 / 74% |
| the prefix is not the start of the search (typos, a change of mind) | 133 | 2.3% / 0.023 / 47% | 0.0% / 0.000 / 36% | 8.3% / 0.060 / 73% |

Dev: 29.3% / 0.205 / 84% for the search bar. A suggestion takes a median of 1.2 ms and 7.3 ms at the 99th
percentile, on one core of a laptop. The full tables are in `evaluation/suggestions/results/report.md`.

For scale: in the AmazonQAC paper a prefix tree over all Amazon searches reaches 25.3% success among 10 suggestions,
a large language model prompted with examples 21.2–24.0%, and Mistral-7B fine-tuned on hundreds of millions of
examples 37.0%. Those numbers cover all of Amazon and 10 suggestions, so they only give the order of magnitude.

The metric rewards guessing what an Amazon shopper typed, not whether the catalog can answer it. On 2026-12-06 the
suggestions were changed on dev to stop suggesting what the catalog cannot answer, which this metric cannot see:

| Change | What it fixes | On dev |
| --- | --- | --- |
| shopper queries and completions that would find nothing are left out | "cargo pants women", "dress for men" led to an empty page | suggestions with no results: 64 of 2,700 → 1 of 2,600 |
| completions only where fewer than 5 shopper queries are found, and only those that name a product | "black dr" → "black dressy", "black dri fit"; "womens " → "womens fall" | completions shown 243 → 78, without a product word 130 → 0 |
| typos corrected first, a typo told from a word by the word counts | "blakc dres" → "blakc dress"; "taylor swift" → "taylor shift" | success on typos 6.6% → 7.4% |
| one suggestion per query however it is written | "leather jacket women" next to "leather jacket woman" | |
| dots of abbreviations dropped | "apc" found nothing | "apc" → "A.P.C. t-shirt" |
| prices and ages left out of the shopper queries | "dresses under dollars", "sweater for women over" | about 600 shopper queries fewer |

Before and after, test: success 32.7% → 32.1%, MRR 0.226 → 0.225, any 86% → 85%; dev: 29.2% → 29.3%, MRR 0.207 →
0.205, any 86% → 84%. The few searches lost are ones the catalog has nothing for ("purple womens jackets", "brown
bodysuit women"), and fewer prefixes get a suggestion because the wrong ones are gone. Every rule and constant was
chosen on dev; test was computed once for each version.

## Limits and what could come next

- **English only.** Polish text gets no suggestion, or an English look-alike: "spodnie" is corrected to "sponge
  shirt". Polish would need Polish names of the categories and feature values, and Polish shopper queries.
- **What the catalog can answer beyond its filters.** A shopper query passes when each of its words is known
  somewhere in the catalog, so a franchise can slip through: "disney shirts", "death note shirt". Checking the words
  of each query against the products of its category alone flagged 48% of the queries, sensible ones too ("mom
  jeans", "yoga pants", "bell bottom jeans"), so it was not used. A semantic check would need the embeddings of all
  116,856 queries, a paid call.
- **No personal or recent signals.** The ranking is the popularity of September 2023; there is no history of the
  shopper, session, season or trend.
- **Only completions of the typed start.** By design every suggestion starts with what was typed, so "dress black"
  does not find "black dress", unlike the any-order word match of eBay.
- **No price suggestions.** "dress under" is not finished with a price; Amazon's dollar amounts do not fit the
  catalog, and suggesting prices would need thresholds from the catalog's prices.
- **The labels of the catalog suggestions are kinds, not reasons.** The page shows "detail" or "season", not how
  many products have it, which was left out on purpose.

## Files and commands

| File | What it is |
| --- | --- |
| `core/suggest.py` | `Suggester`: reading the text, the three sources, putting them together, typos, `same_query` |
| `core/shopper_queries.py` | `QueryIndex` (completion by prefix), `WordModel` (the n-gram model), `merge_key`, `stem`, `load_words` |
| `offline/amazonqac.py` | `extract` from Hugging Face, `build` of the two data files, `clean` |
| `suggestion_data/shopper_queries.parquet` | the 116,856 shopper queries with their popularity |
| `suggestion_data/shopper_words.parquet` | the 33,664 words with how many searches have them |
| `suggestion_data/shopper_queries.LICENSE.txt` | AmazonQAC attribution, changes and the CDLA-Permissive-2.0 text |
| `server.py`, `static/index.html` | `/api/suggest` and the list under the search bar |
| `tests/test_suggest.py` | 26 tests on a small catalog and a few shopper queries |
| `evaluation/suggestions/evaluate_suggestions.py` | the evaluation; the test set is downloaded to `evaluation/suggestions/data/` |

```bash
python search_ui/offline/amazonqac.py extract --files 20   # once: two columns of 59 GB over HTTP -> data/amazonqac/
python search_ui/offline/amazonqac.py build                # both parquet files, about 10 minutes
python -m pytest search_ui/tests/test_suggest.py           # no data needed
python evaluation/suggestions/evaluate_suggestions.py      # dev and test, a few minutes
```

The tests check, among others, that every suggestion starts with the typed text, that the counts of the suggestions
are the results of their parse, that a filter already typed is not suggested again, that brands come after three
letters, that a word not understood stays in the text, that the word model finishes "dress for wint" but not a text
that names no product, that the corrected text comes first and a word searched often is not a typo, that queries the
catalog has nothing for are left out, that one query is shown once however written, that abbreviations lose their
dots, and that after a negation word only details left out follow and a negated detail is read.
