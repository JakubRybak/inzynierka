# Kategorie i Cechy (Categories & Features)

Kolory produktów są przypisywane wyłącznie przez LLM na podstawie tekstu i wszystkich
zdjęć produktu. Reguły słownikowe pozostawiają `colors` nierozstrzygnięte. Na jednokolorowej
bazie pomijane są kolory małego lokalnego logo, napisu lub grafiki. Duże nadruki,
powtarzające się wzory i kontrastowe panele wnoszą dodatkowe kolory. Po zastosowaniu
tych zasad więcej niż dwie rodziny kolorów oznaczają samo `Multicolor`.


## 1. Tops

### T-shirts
- **`gender`**: `Men`, `Women`
- **`colors`**: `Black`, `White`, `Grey`, `Blue`, `Red`, `Green`, `Pink`, `Beige`, `Brown`, `Yellow`, `Orange`, `Purple`, `Multicolor`
- **`main_composition`**: `Cotton`, `Polyester`, `Acrylic`, `Wool`, `Viscose`, `Elastane`, `Nylon`, `Silk`, `Leather`, `Cashmere`, `Linen`, `Down`, `Fur`
- **`pattern`**: `Solid`, `Striped`, `Plaid`, `Floral`, `Camo`, `Animal Print`, `Polka Dot`, `Other`
- **`sleeve_length`**: `Sleeveless`, `Short Sleeve`, `Three-Quarter Sleeve`, `Long Sleeve`
- **`neckline`**: `Crewneck`, `Scoop Neck`, `V-Neck`, `High Neck`, `Other`
- **`fit`**: `Slim`, `Regular`, `Oversized`
- **`length`**: `Cropped`, `Regular`, `Longline`

### Polos
- **`gender`**: `Men`, `Women`
- **`colors`**: `Black`, `White`, `Grey`, `Blue`, `Red`, `Green`, `Pink`, `Beige`, `Brown`, `Yellow`, `Orange`, `Purple`, `Multicolor`
- **`main_composition`**: `Cotton`, `Polyester`, `Acrylic`, `Wool`, `Viscose`, `Elastane`, `Nylon`, `Silk`, `Leather`, `Cashmere`, `Linen`, `Down`, `Fur`
- **`pattern`**: `Solid`, `Striped`, `Plaid`, `Floral`, `Camo`, `Animal Print`, `Polka Dot`, `Other`
- **`sleeve_length`**: `Sleeveless`, `Short Sleeve`, `Three-Quarter Sleeve`, `Long Sleeve`
- **`fit`**: `Slim`, `Regular`, `Oversized`

### Tank tops & Camisoles
- **`gender`**: `Men`, `Women`
- **`colors`**: `Black`, `White`, `Grey`, `Blue`, `Red`, `Green`, `Pink`, `Beige`, `Brown`, `Yellow`, `Orange`, `Purple`, `Multicolor`
- **`main_composition`**: `Cotton`, `Polyester`, `Acrylic`, `Wool`, `Viscose`, `Elastane`, `Nylon`, `Silk`, `Leather`, `Cashmere`, `Linen`, `Down`, `Fur`
- **`pattern`**: `Solid`, `Striped`, `Plaid`, `Floral`, `Camo`, `Animal Print`, `Polka Dot`, `Other`
- **`strap_style`**: `Standard`, `Racerback`, `Halter`, `One-Shoulder`, `Strapless`, `Off-Shoulder`, `Other`
- **`strap_width`**: `Wide`, `Spaghetti`, `Other`, `Not Applicable`
- **`neckline`**: `Crewneck`, `Scoop Neck`, `V-Neck`, `High Neck`, `Other`
- **`fit`**: `Slim`, `Regular`, `Oversized`
- **`length`**: `Cropped`, `Regular`, `Longline`

### Bodysuits
- **`gender`**: `Men`, `Women`
- **`colors`**: `Black`, `White`, `Grey`, `Blue`, `Red`, `Green`, `Pink`, `Beige`, `Brown`, `Yellow`, `Orange`, `Purple`, `Multicolor`
- **`main_composition`**: `Cotton`, `Polyester`, `Acrylic`, `Wool`, `Viscose`, `Elastane`, `Nylon`, `Silk`, `Leather`, `Cashmere`, `Linen`, `Down`, `Fur`
- **`pattern`**: `Solid`, `Striped`, `Plaid`, `Floral`, `Camo`, `Animal Print`, `Polka Dot`, `Other`
- **`sleeve_length`**: `Sleeveless`, `Short Sleeve`, `Three-Quarter Sleeve`, `Long Sleeve`
- **`neckline`**: `Crewneck`, `Scoop Neck`, `V-Neck`, `High Neck`, `Other`
- **`strap_style`**: `Standard`, `Standard Sleeved`, `Racerback`, `Halter`, `One-Shoulder`, `Strapless`, `Off-Shoulder`, `Other`
- **`strap_width`**: `Wide`, `Spaghetti`, `Other`, `Not Applicable`

### Zasady

- **`gender`**: single choice.
- **`colors`**: multi choice — 1 lub 2 różne kolory albo samo `Multicolor`, bez koloru dominującego.
- **`main_composition`**: jeden skład głównej części ubrania z udziałami procentowymi sumującymi się do 100%.
- **`pattern`**: single choice.
- **`sleeve_length`**: single choice.
- **`neckline`**: single choice.
- **`fit`**: single choice.
- **`length`**: single choice.
- **`strap_style`**: single choice.
- **`strap_width`**: single choice; w Tank tops & Camisoles wartość `Not Applicable` wtedy i tylko wtedy, gdy cecha `strap_style` ma wartość `Strapless`; w Bodysuits wartość `Not Applicable` wtedy i tylko wtedy, gdy cecha `strap_style` ma wartość `Strapless` lub `Standard Sleeved`.

---

## 2. Shirts & Blouses

### Shirts
- **`gender`**: `Men`, `Women`
- **`colors`**: `Black`, `White`, `Grey`, `Blue`, `Red`, `Green`, `Pink`, `Beige`, `Brown`, `Yellow`, `Orange`, `Purple`, `Multicolor`
- **`main_composition`**: `Cotton`, `Polyester`, `Acrylic`, `Wool`, `Viscose`, `Elastane`, `Nylon`, `Silk`, `Leather`, `Cashmere`, `Linen`, `Down`, `Fur`
- **`pattern`**: `Solid`, `Striped`, `Plaid`, `Floral`, `Camo`, `Animal Print`, `Polka Dot`, `Other`
- **`sleeve_length`**: `Sleeveless`, `Short Sleeve`, `Three-Quarter Sleeve`, `Long Sleeve`
- **`fit`**: `Slim`, `Regular`, `Oversized`
- **`length`**: `Cropped`, `Regular`, `Longline`
- **`collar_type`**: `Point Collar`, `Camp Collar`, `Stand Collar`, `Collarless`, `Other`

### Blouses
- **`gender`**: `Men`, `Women`
- **`colors`**: `Black`, `White`, `Grey`, `Blue`, `Red`, `Green`, `Pink`, `Beige`, `Brown`, `Yellow`, `Orange`, `Purple`, `Multicolor`
- **`main_composition`**: `Cotton`, `Polyester`, `Acrylic`, `Wool`, `Viscose`, `Elastane`, `Nylon`, `Silk`, `Leather`, `Cashmere`, `Linen`, `Down`, `Fur`
- **`pattern`**: `Solid`, `Striped`, `Plaid`, `Floral`, `Camo`, `Animal Print`, `Polka Dot`, `Other`
- **`sleeve_length`**: `Sleeveless`, `Short Sleeve`, `Three-Quarter Sleeve`, `Long Sleeve`
- **`fit`**: `Slim`, `Regular`, `Oversized`
- **`length`**: `Cropped`, `Regular`, `Longline`
- **`neckline`**: `Crewneck`, `Scoop Neck`, `V-Neck`, `High Neck`, `Collared`, `Other`

### Zasady

- **`gender`**: single choice.
- **`colors`**: multi choice — 1 lub 2 różne kolory albo samo `Multicolor`, bez koloru dominującego.
- **`main_composition`**: jeden skład głównej części ubrania z udziałami procentowymi sumującymi się do 100%.
- **`pattern`**: single choice.
- **`sleeve_length`**: single choice.
- **`fit`**: single choice.
- **`length`**: single choice.
- **`collar_type`**: single choice.
- **`neckline`**: single choice.

---

## 3. Sweaters

### Knit Sweaters
- **`gender`**: `Men`, `Women`
- **`colors`**: `Black`, `White`, `Grey`, `Blue`, `Red`, `Green`, `Pink`, `Beige`, `Brown`, `Yellow`, `Orange`, `Purple`, `Multicolor`
- **`main_composition`**: `Cotton`, `Polyester`, `Acrylic`, `Wool`, `Viscose`, `Elastane`, `Nylon`, `Silk`, `Leather`, `Cashmere`, `Linen`, `Down`, `Fur`
- **`pattern`**: `Solid`, `Striped`, `Plaid`, `Floral`, `Camo`, `Animal Print`, `Polka Dot`, `Other`
- **`sleeve_length`**: `Sleeveless`, `Short Sleeve`, `Three-Quarter Sleeve`, `Long Sleeve`
- **`fit`**: `Slim`, `Regular`, `Oversized`
- **`length`**: `Cropped`, `Regular`, `Longline`
- **`hood`**: `With Hood`, `Without Hood`
- **`neckline`**: `Crewneck`, `V-Neck`, `High Neck`, `Collared`, `Other`

### Sweatshirts
- **`gender`**: `Men`, `Women`
- **`colors`**: `Black`, `White`, `Grey`, `Blue`, `Red`, `Green`, `Pink`, `Beige`, `Brown`, `Yellow`, `Orange`, `Purple`, `Multicolor`
- **`main_composition`**: `Cotton`, `Polyester`, `Acrylic`, `Wool`, `Viscose`, `Elastane`, `Nylon`, `Silk`, `Leather`, `Cashmere`, `Linen`, `Down`, `Fur`
- **`pattern`**: `Solid`, `Striped`, `Plaid`, `Floral`, `Camo`, `Animal Print`, `Polka Dot`, `Other`
- **`sleeve_length`**: `Sleeveless`, `Short Sleeve`, `Three-Quarter Sleeve`, `Long Sleeve`
- **`fit`**: `Slim`, `Regular`, `Oversized`
- **`length`**: `Cropped`, `Regular`, `Longline`
- **`hood`**: `With Hood`, `Without Hood`
- **`neckline`**: `Crewneck`, `High Neck`, `Other`

### Hoodies & Zipups
- **`gender`**: `Men`, `Women`
- **`colors`**: `Black`, `White`, `Grey`, `Blue`, `Red`, `Green`, `Pink`, `Beige`, `Brown`, `Yellow`, `Orange`, `Purple`, `Multicolor`
- **`main_composition`**: `Cotton`, `Polyester`, `Acrylic`, `Wool`, `Viscose`, `Elastane`, `Nylon`, `Silk`, `Leather`, `Cashmere`, `Linen`, `Down`, `Fur`
- **`pattern`**: `Solid`, `Striped`, `Plaid`, `Floral`, `Camo`, `Animal Print`, `Polka Dot`, `Other`
- **`sleeve_length`**: `Sleeveless`, `Short Sleeve`, `Three-Quarter Sleeve`, `Long Sleeve`
- **`fit`**: `Slim`, `Regular`, `Oversized`
- **`length`**: `Cropped`, `Regular`, `Longline`
- **`hood`**: `With Hood`, `Without Hood`
- **`closure_type`**: `Pullover`, `Zip`, `Half-Zip`, `Other`

### Cardigans
- **`gender`**: `Men`, `Women`
- **`colors`**: `Black`, `White`, `Grey`, `Blue`, `Red`, `Green`, `Pink`, `Beige`, `Brown`, `Yellow`, `Orange`, `Purple`, `Multicolor`
- **`main_composition`**: `Cotton`, `Polyester`, `Acrylic`, `Wool`, `Viscose`, `Elastane`, `Nylon`, `Silk`, `Leather`, `Cashmere`, `Linen`, `Down`, `Fur`
- **`pattern`**: `Solid`, `Striped`, `Plaid`, `Floral`, `Camo`, `Animal Print`, `Polka Dot`, `Other`
- **`sleeve_length`**: `Sleeveless`, `Short Sleeve`, `Three-Quarter Sleeve`, `Long Sleeve`
- **`fit`**: `Slim`, `Regular`, `Oversized`
- **`length`**: `Cropped`, `Regular`, `Longline`
- **`hood`**: `With Hood`, `Without Hood`
- **`closure_type`**: `Button`, `Open Front`, `Other`
- **`neckline`**: `Crewneck`, `V-Neck`, `High Neck`, `Collared`, `Other`

### Zasady

- **`gender`**: single choice.
- **`colors`**: multi choice — 1 lub 2 różne kolory albo samo `Multicolor`, bez koloru dominującego.
- **`main_composition`**: jeden skład głównej części ubrania z udziałami procentowymi sumującymi się do 100%.
- **`pattern`**: single choice.
- **`sleeve_length`**: single choice.
- **`fit`**: single choice.
- **`length`**: single choice.
- **`hood`**: single choice.
- **`closure_type`**: single choice.
- **`neckline`**: single choice.

---

## 4. Jackets & Coats

### Classic Coats
- **`gender`**: `Men`, `Women`
- **`colors`**: `Black`, `White`, `Grey`, `Blue`, `Red`, `Green`, `Pink`, `Beige`, `Brown`, `Yellow`, `Orange`, `Purple`, `Multicolor`
- **`main_composition`**: `Cotton`, `Polyester`, `Acrylic`, `Wool`, `Viscose`, `Elastane`, `Nylon`, `Silk`, `Leather`, `Cashmere`, `Linen`, `Down`, `Fur`
- **`lining_composition`**: `Cotton`, `Polyester`, `Acrylic`, `Wool`, `Viscose`, `Elastane`, `Nylon`, `Silk`, `Leather`, `Cashmere`, `Linen`, `Down`, `Fur`, `Unlined`, `Unknown`
- **`pattern`**: `Solid`, `Striped`, `Plaid`, `Floral`, `Camo`, `Animal Print`, `Polka Dot`, `Other`
- **`hood`**: `With Hood`, `Without Hood`
- **`coat_style`**: `Standard`, `Parka`, `Other`
- **`closure_type`**: `Zip`, `Button`, `Press-Stud`, `Double-Breasted`, `Belted`, `Open Front`, `Other`
- **`collar_type`**: `Lapel Collar`, `Point Collar`, `Stand Collar`, `Other`
- **`insulation`**: `Down`, `Synthetic Padding`, `Shearling Lined`, `Fleece Lined`, `Uninsulated`, `Other`
- **`length`**: `Short`, `Mid-Length`, `Long`
- **`fit`**: `Oversized`, `Regular`

### Trench Coats
- **`gender`**: `Men`, `Women`
- **`colors`**: `Black`, `White`, `Grey`, `Blue`, `Red`, `Green`, `Pink`, `Beige`, `Brown`, `Yellow`, `Orange`, `Purple`, `Multicolor`
- **`main_composition`**: `Cotton`, `Polyester`, `Acrylic`, `Wool`, `Viscose`, `Elastane`, `Nylon`, `Silk`, `Leather`, `Cashmere`, `Linen`, `Down`, `Fur`
- **`lining_composition`**: `Cotton`, `Polyester`, `Acrylic`, `Wool`, `Viscose`, `Elastane`, `Nylon`, `Silk`, `Leather`, `Cashmere`, `Linen`, `Down`, `Fur`, `Unlined`, `Unknown`
- **`pattern`**: `Solid`, `Striped`, `Plaid`, `Floral`, `Camo`, `Animal Print`, `Polka Dot`, `Other`
- **`hood`**: `With Hood`, `Without Hood`
- **`closure_type`**: `Zip`, `Button`, `Press-Stud`, `Double-Breasted`, `Belted`, `Open Front`, `Other`
- **`collar_type`**: `Lapel Collar`, `Point Collar`, `Stand Collar`, `Other`
- **`insulation`**: `Down`, `Synthetic Padding`, `Shearling Lined`, `Fleece Lined`, `Uninsulated`, `Other`
- **`length`**: `Short`, `Mid-Length`, `Long`
- **`fit`**: `Oversized`, `Regular`

### Jackets
- **`gender`**: `Men`, `Women`
- **`colors`**: `Black`, `White`, `Grey`, `Blue`, `Red`, `Green`, `Pink`, `Beige`, `Brown`, `Yellow`, `Orange`, `Purple`, `Multicolor`
- **`main_composition`**: `Cotton`, `Polyester`, `Acrylic`, `Wool`, `Viscose`, `Elastane`, `Nylon`, `Silk`, `Leather`, `Cashmere`, `Linen`, `Down`, `Fur`
- **`lining_composition`**: `Cotton`, `Polyester`, `Acrylic`, `Wool`, `Viscose`, `Elastane`, `Nylon`, `Silk`, `Leather`, `Cashmere`, `Linen`, `Down`, `Fur`, `Unlined`, `Unknown`
- **`pattern`**: `Solid`, `Striped`, `Plaid`, `Floral`, `Camo`, `Animal Print`, `Polka Dot`, `Other`
- **`hood`**: `With Hood`, `Without Hood`
- **`jacket_style`**: `Biker`, `Denim`, `Windbreaker`, `Other`
- **`closure_type`**: `Zip`, `Button`, `Press-Stud`, `Double-Breasted`, `Belted`, `Open Front`, `Other`
- **`collar_type`**: `Lapel Collar`, `Point Collar`, `Stand Collar`, `Other`
- **`insulation`**: `Down`, `Synthetic Padding`, `Shearling Lined`, `Fleece Lined`, `Uninsulated`, `Other`
- **`length`**: `Cropped`, `Regular`, `Longline`
- **`fit`**: `Oversized`, `Regular`

### Bombers
- **`gender`**: `Men`, `Women`
- **`colors`**: `Black`, `White`, `Grey`, `Blue`, `Red`, `Green`, `Pink`, `Beige`, `Brown`, `Yellow`, `Orange`, `Purple`, `Multicolor`
- **`main_composition`**: `Cotton`, `Polyester`, `Acrylic`, `Wool`, `Viscose`, `Elastane`, `Nylon`, `Silk`, `Leather`, `Cashmere`, `Linen`, `Down`, `Fur`
- **`lining_composition`**: `Cotton`, `Polyester`, `Acrylic`, `Wool`, `Viscose`, `Elastane`, `Nylon`, `Silk`, `Leather`, `Cashmere`, `Linen`, `Down`, `Fur`, `Unlined`, `Unknown`
- **`pattern`**: `Solid`, `Striped`, `Plaid`, `Floral`, `Camo`, `Animal Print`, `Polka Dot`, `Other`
- **`hood`**: `With Hood`, `Without Hood`
- **`closure_type`**: `Zip`, `Button`, `Press-Stud`, `Double-Breasted`, `Belted`, `Open Front`, `Other`
- **`insulation`**: `Down`, `Synthetic Padding`, `Shearling Lined`, `Fleece Lined`, `Uninsulated`, `Other`
- **`length`**: `Cropped`, `Regular`, `Longline`
- **`fit`**: `Oversized`, `Regular`

### Vests
- **`gender`**: `Men`, `Women`
- **`colors`**: `Black`, `White`, `Grey`, `Blue`, `Red`, `Green`, `Pink`, `Beige`, `Brown`, `Yellow`, `Orange`, `Purple`, `Multicolor`
- **`main_composition`**: `Cotton`, `Polyester`, `Acrylic`, `Wool`, `Viscose`, `Elastane`, `Nylon`, `Silk`, `Leather`, `Cashmere`, `Linen`, `Down`, `Fur`
- **`lining_composition`**: `Cotton`, `Polyester`, `Acrylic`, `Wool`, `Viscose`, `Elastane`, `Nylon`, `Silk`, `Leather`, `Cashmere`, `Linen`, `Down`, `Fur`, `Unlined`, `Unknown`
- **`pattern`**: `Solid`, `Striped`, `Plaid`, `Floral`, `Camo`, `Animal Print`, `Polka Dot`, `Other`
- **`hood`**: `With Hood`, `Without Hood`
- **`closure_type`**: `Zip`, `Button`, `Press-Stud`, `Double-Breasted`, `Belted`, `Open Front`, `Other`
- **`insulation`**: `Down`, `Synthetic Padding`, `Shearling Lined`, `Fleece Lined`, `Uninsulated`, `Other`
- **`length`**: `Cropped`, `Regular`, `Longline`
- **`fit`**: `Oversized`, `Regular`

### Zasady

- **`gender`**: single choice.
- **`colors`**: multi choice — 1 lub 2 różne kolory albo samo `Multicolor`, bez koloru dominującego.
- **`main_composition`**: jeden skład z udziałami procentowymi sumującymi się do 100%.
- **`lining_composition`**: skład z udziałami procentowymi sumującymi się do 100% albo samodzielne `Unlined` lub `Unknown`.
- **`pattern`**: single choice.
- **`hood`**: single choice.
- **`coat_style`**: single choice.
- **`jacket_style`**: single choice.
- **`closure_type`**: multi choice, bez powtórzeń; `Other` i `Open Front` występują samodzielnie.
- **`collar_type`**: single choice.
- **`insulation`**: single choice.
- **`length`**: single choice.
- **`fit`**: single choice.

---

## 5. Pants

### Trousers
- **`gender`**: `Men`, `Women`
- **`colors`**: `Black`, `White`, `Grey`, `Blue`, `Red`, `Green`, `Pink`, `Beige`, `Brown`, `Yellow`, `Orange`, `Purple`, `Multicolor`
- **`main_composition`**: `Cotton`, `Polyester`, `Acrylic`, `Wool`, `Viscose`, `Elastane`, `Nylon`, `Silk`, `Leather`, `Cashmere`, `Linen`, `Down`, `Fur`
- **`pattern`**: `Solid`, `Striped`, `Plaid`, `Floral`, `Camo`, `Animal Print`, `Polka Dot`, `Other`
- **`fit`**: `Skinny`, `Slim`, `Regular`, `Relaxed`
- **`leg_shape`**: `Straight`, `Tapered`, `Wide-Leg`, `Flared`, `Other`
- **`length`**: `Cropped`, `Full-Length`
- **`rise`**: `High-Rise`, `Mid-Rise`, `Low-Rise`
- **`waistband_type`**: `Structured`, `Elasticized`, `Other`
- **`cuff_style`**: `Open Hem`, `Elasticized Cuff`, `Zippered Cuff`, `Other`

### Cargo Pants
- **`gender`**: `Men`, `Women`
- **`colors`**: `Black`, `White`, `Grey`, `Blue`, `Red`, `Green`, `Pink`, `Beige`, `Brown`, `Yellow`, `Orange`, `Purple`, `Multicolor`
- **`main_composition`**: `Cotton`, `Polyester`, `Acrylic`, `Wool`, `Viscose`, `Elastane`, `Nylon`, `Silk`, `Leather`, `Cashmere`, `Linen`, `Down`, `Fur`
- **`pattern`**: `Solid`, `Striped`, `Plaid`, `Floral`, `Camo`, `Animal Print`, `Polka Dot`, `Other`
- **`fit`**: `Skinny`, `Slim`, `Regular`, `Relaxed`
- **`leg_shape`**: `Straight`, `Tapered`, `Wide-Leg`, `Flared`, `Other`
- **`length`**: `Cropped`, `Full-Length`
- **`rise`**: `High-Rise`, `Mid-Rise`, `Low-Rise`
- **`waistband_type`**: `Structured`, `Elasticized`, `Other`
- **`cuff_style`**: `Open Hem`, `Elasticized Cuff`, `Zippered Cuff`, `Other`

### Sweatpants & Lounge Pants
- **`gender`**: `Men`, `Women`
- **`colors`**: `Black`, `White`, `Grey`, `Blue`, `Red`, `Green`, `Pink`, `Beige`, `Brown`, `Yellow`, `Orange`, `Purple`, `Multicolor`
- **`main_composition`**: `Cotton`, `Polyester`, `Acrylic`, `Wool`, `Viscose`, `Elastane`, `Nylon`, `Silk`, `Leather`, `Cashmere`, `Linen`, `Down`, `Fur`
- **`pattern`**: `Solid`, `Striped`, `Plaid`, `Floral`, `Camo`, `Animal Print`, `Polka Dot`, `Other`
- **`fit`**: `Skinny`, `Slim`, `Regular`, `Relaxed`
- **`leg_shape`**: `Straight`, `Tapered`, `Wide-Leg`, `Flared`, `Other`
- **`length`**: `Cropped`, `Full-Length`
- **`rise`**: `High-Rise`, `Mid-Rise`, `Low-Rise`
- **`waistband_type`**: `Structured`, `Elasticized`, `Other`
- **`cuff_style`**: `Open Hem`, `Elasticized Cuff`, `Zippered Cuff`, `Other`

### Jeans
- **`gender`**: `Men`, `Women`
- **`colors`**: `Black`, `White`, `Grey`, `Blue`, `Red`, `Green`, `Pink`, `Beige`, `Brown`, `Yellow`, `Orange`, `Purple`, `Multicolor`
- **`main_composition`**: `Cotton`, `Polyester`, `Acrylic`, `Wool`, `Viscose`, `Elastane`, `Nylon`, `Silk`, `Leather`, `Cashmere`, `Linen`, `Down`, `Fur`
- **`pattern`**: `Solid`, `Striped`, `Plaid`, `Floral`, `Camo`, `Animal Print`, `Polka Dot`, `Other`
- **`fit`**: `Skinny`, `Slim`, `Regular`, `Relaxed`
- **`leg_shape`**: `Straight`, `Tapered`, `Wide-Leg`, `Flared`, `Other`
- **`length`**: `Cropped`, `Full-Length`
- **`rise`**: `High-Rise`, `Mid-Rise`, `Low-Rise`
- **`waistband_type`**: `Structured`, `Elasticized`, `Other`
- **`cuff_style`**: `Open Hem`, `Elasticized Cuff`, `Zippered Cuff`, `Other`
- **`distressing`**: `Clean`, `Faded`, `Distressed`

### Zasady

- **`gender`**: single choice.
- **`colors`**: multi choice — 1 lub 2 różne kolory albo samo `Multicolor`, bez koloru dominującego.
- **`main_composition`**: jeden skład głównej części ubrania z udziałami procentowymi sumującymi się do 100%.
- **`pattern`**: single choice.
- **`fit`**: single choice.
- **`leg_shape`**: single choice.
- **`length`**: single choice.
- **`rise`**: single choice.
- **`waistband_type`**: single choice.
- **`cuff_style`**: single choice.
- **`distressing`**: multi choice, bez powtórzeń; `Clean` występuje samodzielnie.

---

## 6. Shorts

### Shorts
- **`gender`**: `Men`, `Women`
- **`colors`**: `Black`, `White`, `Grey`, `Blue`, `Red`, `Green`, `Pink`, `Beige`, `Brown`, `Yellow`, `Orange`, `Purple`, `Multicolor`
- **`main_composition`**: `Cotton`, `Polyester`, `Acrylic`, `Wool`, `Viscose`, `Elastane`, `Nylon`, `Silk`, `Leather`, `Cashmere`, `Linen`, `Down`, `Fur`
- **`pattern`**: `Solid`, `Striped`, `Plaid`, `Floral`, `Camo`, `Animal Print`, `Polka Dot`, `Other`
- **`fit`**: `Skinny`, `Slim`, `Regular`, `Relaxed`
- **`waistband_type`**: `Structured`, `Elasticized`, `Other`
- **`length`**: `Short`, `Mid-Length`, `Long`
- **`rise`**: `High-Rise`, `Mid-Rise`, `Low-Rise`
- **`shorts_type`**: `Denim`, `Cargo`, `Sweatshorts`, `Athletic`, `Tailored`, `Other`

### Zasady

- **`gender`**: single choice.
- **`colors`**: multi choice — 1 lub 2 różne kolory albo samo `Multicolor`, bez koloru dominującego.
- **`main_composition`**: jeden skład głównej części ubrania z udziałami procentowymi sumującymi się do 100%.
- **`pattern`**: single choice.
- **`fit`**: single choice.
- **`waistband_type`**: single choice.
- **`length`**: single choice.
- **`rise`**: single choice.
- **`shorts_type`**: single choice.

---

## 7. Skirts

### Skirts
- **`gender`**: `Men`, `Women`
- **`colors`**: `Black`, `White`, `Grey`, `Blue`, `Red`, `Green`, `Pink`, `Beige`, `Brown`, `Yellow`, `Orange`, `Purple`, `Multicolor`
- **`main_composition`**: `Cotton`, `Polyester`, `Acrylic`, `Wool`, `Viscose`, `Elastane`, `Nylon`, `Silk`, `Leather`, `Cashmere`, `Linen`, `Down`, `Fur`
- **`pattern`**: `Solid`, `Striped`, `Plaid`, `Floral`, `Camo`, `Animal Print`, `Polka Dot`, `Other`
- **`length`**: `Mini`, `Midi`, `Maxi`
- **`skirt_silhouette`**: `Fitted`, `Straight`, `A-Line`, `Other`
- **`skirt_type`**: `Pleated`, `Wrap`, `Asymmetric`, `Tiered`, `Ruffled`, `Other`
- **`rise`**: `High-Rise`, `Mid-Rise`, `Low-Rise`

### Zasady

- **`gender`**: single choice.
- **`colors`**: multi choice — 1 lub 2 różne kolory albo samo `Multicolor`, bez koloru dominującego.
- **`main_composition`**: jeden skład głównej części ubrania z udziałami procentowymi sumującymi się do 100%.
- **`pattern`**: single choice.
- **`length`**: single choice.
- **`skirt_silhouette`**: single choice.
- **`skirt_type`**: multi choice, bez powtórzeń; `Other` występuje samodzielnie.
- **`rise`**: single choice.

---

## 8. Dresses

### Dresses
- **`gender`**: `Men`, `Women`
- **`colors`**: `Black`, `White`, `Grey`, `Blue`, `Red`, `Green`, `Pink`, `Beige`, `Brown`, `Yellow`, `Orange`, `Purple`, `Multicolor`
- **`main_composition`**: `Cotton`, `Polyester`, `Acrylic`, `Wool`, `Viscose`, `Elastane`, `Nylon`, `Silk`, `Leather`, `Cashmere`, `Linen`, `Down`, `Fur`
- **`pattern`**: `Solid`, `Striped`, `Plaid`, `Floral`, `Camo`, `Animal Print`, `Polka Dot`, `Other`
- **`length`**: `Mini`, `Midi`, `Maxi`
- **`sleeve_length`**: `Sleeveless`, `Short Sleeve`, `Three-Quarter Sleeve`, `Long Sleeve`
- **`neckline`**: `Crewneck`, `Scoop Neck`, `V-Neck`, `High Neck`, `Collared`, `Other`
- **`dress_silhouette`**: `Fitted`, `Straight`, `A-Line`, `Other`
- **`dress_type`**: `Slip`, `Shirt Dress`, `Wrap`, `Sweater Dress`, `Sweatshirt Dress`, `T-Shirt Dress`, `Other`
- **`strap_style`**: `Standard`, `Standard Sleeved`, `Racerback`, `Halter`, `One-Shoulder`, `Strapless`, `Off-Shoulder`, `Other`
- **`strap_width`**: `Wide`, `Spaghetti`, `Other`, `Not Applicable`

### Zasady

- **`gender`**: single choice.
- **`colors`**: multi choice — 1 lub 2 różne kolory albo samo `Multicolor`, bez koloru dominującego.
- **`main_composition`**: jeden skład głównej części ubrania z udziałami procentowymi sumującymi się do 100%.
- **`pattern`**: single choice.
- **`length`**: single choice.
- **`sleeve_length`**: single choice.
- **`neckline`**: single choice.
- **`dress_silhouette`**: single choice.
- **`dress_type`**: multi choice, bez powtórzeń; `Other` występuje samodzielnie.
- **`strap_style`**: single choice.
- **`strap_width`**: single choice; wartość `Not Applicable` wtedy i tylko wtedy, gdy cecha `strap_style` ma wartość `Strapless` lub `Standard Sleeved`.
