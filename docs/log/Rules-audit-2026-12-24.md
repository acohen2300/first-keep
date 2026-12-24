# The rules audit, Dec 24 2026

Albert, Dec 24 08:23 (N868): "We need to take some time to make sure our "building rules" core values etc are followed and all citation, index and sources are correct and up to date."

What was read: RULES.md whole; every book whole by script (16 books, 50 looks, 4,145 entries); all 97 laws against the math; the 113 measures that rest on outside sources, the Mass and Ground books; the six code files by script for numbers, words, colours and copies; RULINGS from Dec 21 on. Thirteen sources were taken to the web. Nothing here was done by a helper.

How to read the marks: FIXED is mended in this build. YOURS is a call only Albert can make. OPEN is known, written down, and not fixed.

## 1. The index

- The books' first lines say "INDEX.md is written from it", and the Comments book names COMMENTS and MASTER. None of those pages existed. They were written by the old gate (v100's index.py) and were left behind at the fresh start of Nov 20. FIXED: `tools/index.py` writes four pages into `docs/index` from the books and the code, never by hand:
  - INDEX.md: every entry of every book by its code, its name, its value, what it cites.
  - CITATIONS.md: every source by its code, its kind, whether it was opened, what uses it.
  - INDEX-CITATIONS.md: every law with its sources and what uses it; every source with what uses it.
  - MASTER.md: each code file, the whys it carries in order, and the laws and entries each why names with their sources.
- A rule in the check fails if any page is not exactly what the books say. So a book cannot change without its index.

## 2. The books against themselves

| Found | Count | Now |
|---|---|---|
| Laws nothing names | 9 | FIXED. Six belonged to maps and rules the game no longer has and are removed with the six sources only they named: heat loss (QAP), breaking (QAS), lake sizes and their draw (QBA, QBH), the shoreline index (QBC), the woods' ranked edge (QCP). Three the code applies: the river's width (QBB, reworded to what the code does), the fords (QBI, reworded; D33, D374, D456 now name it), walking (QBM; D85, D86 now name it). |
| Sources that did not say whether they were opened | 76 | FIXED. 69 were (his words, or read); 7 were not and say so: N619, N630, N631, N667, N721, N722, N755. |
| Measures with neither a source nor a law | 7 | FIXED. D457 to D462 were moved out of the code under rule 1 and now cite it (N557); D690 quoted his words with no source beside them (N872). |
| Measure with no unit | 1 | FIXED (D467). |
| Law with no source | 1 | FIXED (QBW, the opening view: N115, N287). |
| Sources no entry names | 58 | Left. All 58 are his rulings, kept as the record; the check allows that. |

Four rules now keep these, and a fifth keeps the index. Each was run on the books as they were and failed there.

Left as found:
- N112 and N114 still read "Design: v100 floors (Albert to confirm)". 92 entries rest on them (77 and 15): the zones, depths, fords, lanes and other numbers of the first floors. YOURS: say they stand and the record will say so.
- N721, N722 and N755 are filed as "chosen" though they are outside sources written from memory (Pandolf and Tobler; Vegetius; the tocsin). They are honest about it in their words.
- Comments write "N52", "N61" and "N63 (N386)" meaning his old build-list items, not sources. The check's loose-source rule would count them as naming a source. A weak spot, not a fault today.

## 3. The laws against the math

All 97 read. The formulas that carry numbers were checked from first principles or from what Claude knows of the source: the sun's height, the moon's lit share, Koschmieder and the three water-content laws, the raindrop's speed, Rothermel's damping, Magnus, the hex packing's 0.525, SIR, Briggs's two-thirds, the Shore Protection Manual's five wave forms, Rayleigh's exceedance, the M2 tide's 12.42 h, the shock classes, the wind chill's four coefficients, Helland's black-body fit, Hedstrom and Pomeroy's snow load and density, Pandolf's four coefficients, Tobler.

One is wrong.

- **The fractal line (QAZ; `fractal` and `fractal2` in index.html).** OPEN, YOURS. The code sums sine waves of whole-number frequencies 1 to K with heights k^-H, H = 2 - D, and the book says the line then has fractal dimension D. It does not. With whole-number frequencies a line of dimension D needs heights k^-(H + 1/2); k^-H is right only when each frequency is a fixed multiple of the last (Weierstrass). So every such line is rougher than the dimension its entry cites, by about half a unit:

  | Where | Entry | Says | Is about |
  |---|---|---|---|
  | The relief, 24 waves | D380 dim | 1.2 | 1.7 |
  | Home and free rings' edges, 10 terms | D456 home.dim | 1.25 | 1.75 |
  | A river's bends, 6 terms | D456 river.dim | 1.3 | 1.8 |
  | A road's wander | D379 dim | 1.3 | 1.8 |
  | The wind's gusts, the sea breeze | D229, D491 dim | 1.2 | 1.7 |
  | The Market's mood | D474 dim | 1.5 | not a line at all in the limit |

  In plain terms: the smallest wiggles are three to five times bigger than a real coast or hillside of the cited roughness would have. Found Dec 14 (LIST, the formula check) and never put to him as a call. Fixing the exponent makes every coast, river and hill smoother, changes every map on every seed, and moves the land most of the check's tests stand on. Two honest ways out: fix the math and take the new maps, or keep the maps and change the book's numbers to what the lines really are.

## 4. The numbers against their sources

Thirteen sources taken to the web today.

| Source | Game number | Result |
|---|---|---|
| N79 Marine Corps drill | walk 1.52 m/s | As the book says: 120 steps of 30 in a minute (the depots' own teach-backs). The 1980 manual is found at DTIC, not read through. |
| N257 Nielsen | 0.1, 1, 10 s | As the book says. Opened. |
| N181 Pugh 1971 | wind drag as a square | As the book says (abstract). Opened. |
| N29 Broadbalk | unmanured wheat 1 t/ha | As the book says (Rothamsted's own page). White still not opened. |
| N685 Roar Ege | beating 1.7 knots, rowing 2.0 and 3.2 | As the book says. Opened. |
| N686 Helge Ask, Sea Stallion | 5 to 6 knots; 60 degrees; rowing against tacking | As the book says, again through the search's extracts; the page's body did not open. |
| N279 FM 21-18 | 4 km/h road, 2.4 cross-country | 4 read in the manual. 2.4 is one of its four standard rates; its table did not come through. |
| N403 Jefferson and McGee | channel heads at A·S^1.27 = 380 | As the book says. |
| N812 Conwy | wall 1.8 m thick | As the book says (others give 1.68 m). |
| N400 British Army 1920 | a load of 18 to 20 kg | As the book says. |
| N275 AR 40-25 | cold ration 0.385 | **Wrong source named.** The regulation's cold figure, 4,500 kcal, is right. Its ordinary figure is 3,200, not the 3,250 the entry gave it. The 3,250 is real but is the Army's 2013 garrison figure (N345). FIXED in words: D354 and D211 now name N345. No number moved. YOURS: the regulation's own pair makes it 0.406; the game keeps 0.385. |
| N7 Gabriel and Neumann | rain's odds 0.12, 0.65 an hour | **Not the paper's numbers.** The paper's chain is by the day at Tel Aviv, 0.25 and about 0.66. FIXED: D102 says the odds are the game's own, tuning. |
| N71 FM 21-18 | walk 1.52 m/s | **Wrong source named.** The manual, opened, gives the march as 106 steps of 30 in a minute, 4 km/h (1.11 m/s). The 120 steps of quick time is the drill manuals' (N79). FIXED in N71's words. The game's walk is drill's quick time, a third faster than the manual's march; the number is sourced (N79) and stands. |
| N189 Park 2011 | arrow drag 6e-5 | The paper's numbers could not be read (the book said so). FIXED: measured values found, drag coefficient 1.5 to 2.6, cited as N873; the game's "about 2" stands. |

Ten of thirteen as written; three entries named the wrong source for a number (N71 was found afterwards, reading the whole list); one gap closed. No game number was wrong.

Not opened and still not opened: 46 outside sources. 38 were read against what Claude knows and nothing wrong was found: N67, N80, N259, N261, N273, N274, N276, N277, N280, N281, N291, N305, N323, N389, N405, N605, N619, N630, N631, N635, N667, N687 to N694, N698, N716, N746, N763, N790, N721, N722, N755. N405's "2.1 to 2.3" was not confirmed. That is a check from memory, not an opening, and the Citations page still shows each as to open.

Standing gaps the books already admit (N524): the Mass book's weapon weights and blow speeds (W7 to W13, W19 to W22) and the animals' heights, centres of mass and strides (W2 to W5, W23) have no opened source. OPEN.

The rest: all 281 outside sources were then read, one by one, against what Claude knows of each (the Danegeld's sums, Hyginus's tents, the gust factors, the bar's modes, Ebbinghaus, the Twelve Tables and the Statute of Winchester, Polybius, the Armouries' elephant armour, the aqueducts, Rochester). One more fault came out of it, N71 in the table. The 257 research dates were read the same way: none wrong. That is a reading from memory, not a reopening: about 220 sources marked opened were not opened again today.

## 5. The code rules, 1 to 12

**Rule 1, one home, no number in code.** Kept by a ceiling, not met.
- 4,629 typed numbers stand in the code under ceilings that may only fall: index.html 4,571, menu.js 24, sound.js 15, econ.js 9, combat.js 7, ai.js 3.
- About 4,240 of index.html's are the drawn art (units, buildings, finds), with 521 typed colours beside them (327 different; the Colours book holds 43). The drawings still stand in for a unit until its picture loads. YOURS: retire the drawn units now that every unit has pictures, or keep them as the stand-in.
- Outside the art, 339. Most are math (2, 3, 4), the dice's constants and unit conversions. About 60 are chosen numbers in live code: the shadows (0.02, 40, 0.7, 200, 18, 2.5), the chunk size 32, a figure's box 26 by 30 and pad 3, a building's box (40, 12, 10), the tool pose's frames. OPEN: a small build moves them to the book.
- Words: none the screen shows are typed in code. Copies: no number is kept in two entries (31 look-alikes are coincidence). The Sound book types the same five notes in several sounds; a note table would be one home.

**Rules 3 and 4, real math, cited and indexed, tuning marked.** Sections 1 to 4 above. 65 measures say "tuning". 56 say the number is Claude's and his to move: D123, D124, D125, D138, D139, D230, D252, D256, D286, D291, D335, D375, D420, D472, D480, D481, D483, D488 to D495, D497 to D499, D520, D530, D540, D541, D550, D600, D690, D706, D707, D712 to D720, D722, D724, D729, D731, D732, D734 to D736, D738, D739. Each says so in its own words; none was put to him one by one.

**Rule 10, nothing new unless we both agree.** Section 6.

**Rule 11, tests check the rules; untouched code proven by diff.** Broken, FIXED. RULES.md says each build starts by writing `tools/build.txt`. One list begun on Dec 22 at v212 was still open at v227, fifteen builds on, and named 97 of the 125 files, so the proof by diff covered almost nothing. The list is started again at v227's record (25 files), and a new rule fails any list that starts before the last published build.

**Rules 2, 5 to 9, 12.** Not testable by script. Nothing found against them in what was read; that is a reading, not a proof.

## 6. The workflow rule: "Nothing is built until Albert says build"

Built since the night of Dec 23 without that word:

| What | On what footing |
|---|---|
| The computers' Pioneers, their wall towers and men on walls, pirates after every side's boats (E3648 to E3650) | His pipeline order (P34 in its place) and "whatever one can do all can do". The picks inside it were Claude's. |
| Fire spreads with the wind (E3652) | At 02:40 it was listed as waiting. By 05:00 a source was found and it was built. Not asked. |
| A walled-out computer raises a Siege workshop, owes itself the cost, holds its levy (E3656) | Claude's reading of "They should spend to win." A change in how the computers play. Not asked. |
| A refused line says why (E3653); a wave waits only for Pioneers at work (E3654) | Fixes of faults found in his log and in Claude's own work. |
| A boat on the sand is told so (E3655) | His question "do boats run ashore?". New words. |
| The boats' paints levelled on their sides | His report "Some units change colors". |
| The pale wound layer removed | His ruling of 08:36. A ruling, not the word. |
| This audit's mends to the books and the tools | His audit order. |

The two that went past the rule are the wind and the walled-out computer. Both are in v227. YOURS: keep, change or take out.

## 7. The world rules

"Every negative has a historically accurate positive solution. Negatives and their remedies are visible in the same place."

Checked by the words the game shows, for what was added since Dec 21: a boat aground says the tide will float her; wall upkeep names its cost and what goes unkept; a badly wounded man says "needs a bed or a Medic"; pirates are announced; snow names snow clearing.

One breach, Claude's: **fire spreading with the wind** (v227) has no words at all. Nothing tells him the wind carries a fire, and no remedy is named. OPEN: it needs its line on the fire warning and a remedy of the period (a firebreak: houses pulled down to leeward; buckets upwind), agreed first.

Not done: a full table of every negative in the game against its remedy and where each shows. Worth doing at the talk on glows, since the lights are how most of them show.

## 8. What changed in this build

- New: `tools/index.py`, `docs/index/` (four pages), N872, N873.
- Books: laws 103 to 97; citations 694 to 690; measures 412, of which D33, D85, D86, D102, D211, D354, D374, D380, D456 to D462, D467, D479, D690 changed in words, cites or law only. No value changed.
- Check: six new rules (four of the books, the index, the build list).
- `tools/build.txt` started again at v227.
- The game's code: untouched by the audit.
