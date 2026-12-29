# Hospital

Školní terminálový plánovač hledá přípustné rozpisy lékařů. Každý den má dvě navazující dvanáctihodinové směny. Jde o výukový model. Skutečné pracovněprávní a mzdové předpisy neřeší.

## Spuštění

Stačí Python 3.9 nebo novější se standardní knihovnou. Otevři terminál ve složce s main.py. Na Windows můžeš také spustit start.bat dvojklikem.

| Systém | Příkaz |
|---|---|
| Windows | `py -3 main.py` nebo `python main.py` |
| Linux | `python3 main.py` |

Po startu se čeká na příkaz. Pro první pokus zadej tyto příkazy postupně, vždy potvrď Enterem.

```text
LOAD configs/VO1.json
START
STATUS
RESULT 1
```

Pokud ještě probíhá start procesů, zadej STATUS znovu. Po dokončení uvidíš čtyři rozpisy. Další lze zobrazit pomocí RESULT 2, RESULT 3 a RESULT 4. Pro ukázku náhradníků použij stejný postup s configs/template.json a pak NAHRADNIK.

## Ovládání

| Příkaz | Co udělá |
|---|---|
| LOAD cesta | Ověří celý JSON. Po úspěchu ukončí starý výpočet a načte novou nemocnici. Cestu s mezerami piš bez uvozovek. |
| SHOW | Ukáže aktuální konfiguraci včetně změn ze SET. |
| SET | Zeptá se na počet procesů, režim a počet uložených rozpisů. Před změnou použij STOP. Nemění vstupní soubor. |
| START | Spustí nový výpočet. |
| STATUS | Ohlásí čas, aktuální režim, počty, PID a činnost pracovníků. Během výpočtu jde o poslední průběžná hlášení. |
| PAUSE, RESUME | Pozastaví hledání při nejbližší kontrole a pokračuje ze stejného místa. |
| STOP, RESTART | Ukončí aktuální běh, případně ho rovnou spustí od začátku. |
| RESULT číslo | Ukáže uložený rozpis. Číslování začíná jedničkou, samotný RESULT ukáže první. |
| NAHRADNIK nebo NÁHRADNÍK | Zvol číslo rozpisu, datum ve tvaru 2027-01-04, D nebo N a ID původního lékaře. Zobrazí se přípustné přímé náhrady. |
| POTRESTAT | Zvol ID a napiš, co lékař provedl. Program vylosuje žertovný trest. Jde pouze o textovou simulaci bez odesílání zpráv, změn platu nebo rozpisu. |
| HELP, EXIT | Vypíše menu nebo ukončí program včetně pracovníků. |

Pro změnu pravidel uprav soubor, ulož ho a použij znovu LOAD a START. Příkazy nerozlišují malá a velká písmena. Hodnoty JSON jako day jsou citlivé na velikost písmen.

## Vlastní nemocnice

Zkopíruj [šablonu](configs/template.json). JSON piš v UTF-8, používej dvojité uvozovky, bez komentářů a čárky za poslední položkou. Minimální příklad pro jeden den vypadá takto.

```json
{
  "start_date": "2027-01-04",
  "days": 1,
  "day_staff": 1,
  "night_staff": 1,
  "doctors": [
    {"id": 1, "name": "Adam"},
    {"id": 2, "name": "Eva"}
  ]
}
```

Pět uvedených polí je povinných. Počty lékařů na směně jsou přesné a mohou být nulové, days musí být kladné. Bez pravidel smí stejný lékař sloužit ve dne i v noci. Tento příklad má čtyři řešení.

| Další pole nemocnice | Význam |
|---|---|
| max_shifts_per_day | Společný denní limit pro kompatibilitu s jednoduchou konfigurací. |
| defaults | Objekt se společnými limity a zákazy z tabulky níže. Přepíše společný denní limit. Osobní nastavení má poslední slovo. |
| shift_rules | Seznam pravidel pro obsazení směn. |
| run | Objekt s výpočetním nastavením. |

### Lékař

Povinné id je unikátní celé číslo nebo text. ID 1 a "1" nelze v terminálu rozlišit. Povinné name je jméno, surname je nepovinné příjmení. Jména se smí shodovat.

| Pole | Co do něj napsat |
|---|---|
| qualifications | Seznam názvů kvalifikací. Každý lékař se pro jednu kvalifikaci počítá nejvýše jednou. |
| required_partners | Seznam ID. Je-li neprázdný, musí s lékařem sloužit aspoň jeden z uvedených partnerů. Podmínka je jednosměrná. |
| preferred_shift | day nebo night. Ovlivňuje pořadí při hledání, může vyjít i opačná směna. |
| unavailable_days | Seznam konkrétních dat, například ["2027-01-08"]. |
| unavailable_shifts | Seznam ID směn. První den je 0 a 1, druhý 2 a 3. |
| unavailable | Seznam kalendářních podmínek. Každá shoda znamená nepřítomnost. |

### Limity pro lékaře nebo defaults

Číselné limity jsou nezáporná celá čísla. Vynechání nebo null znamená bez daného omezení, nula má skutečný význam. Zákazy jsou true nebo false.

| Pole | Význam |
|---|---|
| min_shifts, max_shifts | Minimum a maximum všech služeb za celé období. |
| max_shifts_per_day | Maximum za jeden kalendářní den. |
| min_shifts_per_week, max_shifts_per_week | Týdenní minimum a maximum všech služeb. |
| min_day_shifts_per_week | Týdenní minimum denních služeb. |
| min_day_shifts, max_day_shifts | Celkový počet denních služeb zdola a shora. |
| min_night_shifts, max_night_shifts | Totéž pro noční služby. |
| max_consecutive_days | Maximální řada pracovních dní. Dvě služby ve stejný den jsou jeden pracovní den. |
| min_rest_hours | Minimální počet hodin mezi koncem služby a začátkem další. Lze zadat i 13. |
| no_day_after_night | Zákaz denní směny ihned po noční. |
| no_consecutive_nights | Zákaz nočních ve dvou sousedních dnech. |

Týden trvá od pondělí do neděle. I první a poslední neúplný týden musí splnit celý týdenní limit za dny v plánu. Noční směna patří ke dni svého začátku. Historie mimo plán se nepředpokládá.

### Kalendář a obsazení

Stejné podmínky fungují v unavailable i shift_rules. V jednom objektu musí platit všechny současně. Prázdný výběr podmínek platí na každou směnu.

| Pole | Význam |
|---|---|
| date | Jedno datum RRRR-MM-DD. |
| from, to | Interval včetně hranic. Každou hranici lze vynechat. Nekombinuj s date. |
| weekdays | Seznam čísel 1 až 7 od pondělí do neděle. |
| shift | day nebo night, jinak obě. |
| except_last | true vynechá poslední výskyt příslušného dne týdne v kalendářním měsíci. |

Lékař nemůže žádné pondělí kromě posledního a do 17. ledna nemůže v noci. Do jeho záznamu patří například tento obsah.

```json
{
  "id": 3,
  "name": "Cyril",
  "unavailable": [
    {"weekdays": [1], "except_last": true},
    {"to": "2027-01-17", "shift": "night"}
  ]
}
```

Každé pravidlo v shift_rules může přidat staff (přesný počet lidí), qualifications (slovník požadovaných minim) a forbidden_pairs (seznam zakázaných dvojic ID). Pozdější staff nebo qualifications nahradí odpovídající starší hodnotu. Prázdný slovník ruší požadované kvalifikace. Zakázané dvojice se sčítají.

```json
[
  {"qualifications": {"chirurgie": 1}},
  {"weekdays": [6, 7], "shift": "day", "staff": 2},
  {"weekdays": [1, 2, 3, 4, 5], "forbidden_pairs": [[5, 6]]},
  {"date": "2027-01-09", "shift": "night", "staff": 3}
]
```

### Výpočet a výsledky

Například `"run": {"processes": 4, "mode": "LIMIT 10", "save": 5}`. Výchozí volba je jeden proces, ALL a 10 ukázek. Počet procesů lze nastavit od 1 do 64.

* ALL prohledá vše, dokud uživatel nezasáhne.
* LIMIT N přijme nejvýše N různých řešení dohromady. N je kladné celé číslo menší než 2⁶³.
* TIMEOUT X zadává kladný počet sekund, například TIMEOUT 2.5. Zahrnuje spuštění i pauzu. Dokončení rozpracované kontroly, zápisy a úklid mohou trvat chvíli navíc. Nula nalezených rozpisů při timeoutu nedokazuje neexistenci řešení.

save může být 0 pro pouhé počítání, počet uložených ukázek nebo text "ALL" pro zápis všech rozpisů. Pozor na volné místo na disku. U velkých úloh používej 0 nebo malou ukázku.

Každé spuštění aplikace má vlastní složku v runs s průběžným hospital.log. Každý výpočet dostane vlastní podsložku, kopii config.json a soubor rozpisy.jsonl. Jeden řádek obsahuje jeden rozpis. Například [[1],[2],[2],[1]] představuje postupně pondělí den, pondělí noc, úterý den a úterý noc. ID odpovídají kopii konfigurace. Starší výstupy zůstávají na disku. RESULT a NAHRADNIK pracují s aktuálním během.

## Scénáře

| Soubor | Očekávaný výsledek |
|---|---|
| [VO1](configs/VO1.json) | 4 rozpisy na 4. a 5. ledna 2027 |
| [VT2](configs/VT2.json) | 4 066 278 rozpisů na 4. až 10. ledna |
| [VU3](configs/VU3.json) | 10 různých rozpisů s chirurgem na každé směně |
| [O4V](configs/O4V.json) | 1 rozpis na 4. až 31. ledna 2027. Poslední pondělí je 25. ledna. |
| [R5X](configs/R5X.json) | Žádný rozpis. V pátek jsou tři lidé na konferenci a jeden na dovolené. Zbývají dvě služby lékařů na čtyři místa. |

## Omezení

Počet možností roste velmi rychle. U dlouhých plánů používej LIMIT nebo TIMEOUT. LIMIT sám neurychlí důkaz, že žádné řešení neexistuje. Rekurze má jednu úroveň na směnu a u plánů kolem 500 dní se může vyčerpat zásobník Pythonu. Pořadí výsledků se mezi procesy liší. Preference nezaručuje nejlepší rozpis. Uložený rozpis se v souboru hledá postupně od začátku. Náhradník mění jedinou směnu a program nezobrazuje individuální důvody odmítnutí.
