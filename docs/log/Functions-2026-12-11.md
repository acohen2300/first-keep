# The functions nobody has sorted: a named list (Dec 11, 2026)

Asked for by Albert on Dec 8 ("the 217 unsorted functions": he did not know what they were; "most are prob good and exciting ideas") and put on his list of Dec 9. His rule for them: kept by default.

**What this is.** "217" was a count made on Nov 20 against an older map of the code that is not in the repository; it had no names. The code has changed too much to rebuild that count, so this is a fresh sweep of v175: every function the two rule files hand out (the economy and the war), and who calls each one. The sweep reads the code by script. What a function does is given from reading it for part 1, and from its name and its place in the code for parts 2 and 3.

**The count.** The economy and the war hand out 371 functions between them.

| Who calls it | Economy | War | Both |
| --- | --- | --- | --- |
| The rules themselves only (it runs with no order from anyone) | 83 | 43 | 126 |
| His screen only | 76 | 24 | 100 |
| The computers only | 31 | 10 | 41 |
| Both, or another file | 62 | 23 | 85 |
| Nothing | 11 | 8 | 19 |

Nothing in this list is cut or changed. Every line is kept unless he says otherwise.

## 1. Built, and nothing calls it (19, with 8 more in the menu and sound files)

Read one by one. "Tests only" means the check calls it and the game does not.

| Name in the code | What it is | Where it stands |
| --- | --- | --- |
| `traps` | The loop that springs traps on whoever steps on them | Off by his ruling of Nov 27, until the Natives lay traps |
| `ambushAt` | Hides picked soldiers in cover beside a tile to spring on a passer | Parked with traps |
| `reinforce`, `reinforcePlan` | Sends picked soldiers to join a named squad's fight | The old battalion system, cut by him Nov 27 |
| `lack`, `cycle` | A squad's missing men against its plan; a squad's dial stepped round | The old battalion system, cut |
| `everyHome` | Calls every soldier and every squad home at once | No button. A candidate for a "Recall all" |
| `fallBack` | The first Fall back: back away from the nearest foe as a group | Tests only; the War card's Fall back is the 5-tile step |
| `crowns` | Scores the four crowns (war, wealth and the rest) | Parked by him Nov 27 |
| `raiseTo` | Rebuilds a building where it stands as a better kind | No button. A candidate for upgrading in place |
| `boxCut` | Clears every tree and bush inside a dragged box | No button |
| `sendOut` | Takes one worker off a workplace | No button; Jobs moves workers another way |
| `letOut` | Lets every sheltering villager of a side out | Not called; All clear does it for him by its own code |
| `investText` | The sentence saying which of a lord's buildings raise a vassal's loyalty | Written for a vassal card that does not exist yet |
| `velOf` | How fast a store is rising or falling, as one number for an arrow | No arrow uses it |
| `lineFor` | Which building's queue would train a given unit | Not called |
| `danger` | Whether a foe stands near a unit | Not called; the fright rule has its own |
| `setHarvest`, `pressNow` | A farm's harvest set by hand; the fishing count cleared | Tests only |
| Menu: `hist`, `histText` | The researches as a timeline by their year in history | No screen shows it |
| Menu: `guideMd` | The whole guide written out as one text file | No button |
| Menu: `ledgerLine`, `slowPct`, `orList`, `books` | A line of a store's ins and outs; a slowing as a percent; a list joined with "or"; the books handed to tests | Leftovers of cards that changed |
| Sound: `ctx`, `toggle` | The sound engine itself; sound on and off | Used from inside the sound file under other names |

## 2. Only his screen gives these orders (the computers never call them)

100 functions. Most are a card's words: a price, a reason a tile is dim, a count. Those are not listed. These are the ones that are an act in the game. Where the computers reach the same end another way, it says so.

| What he can do | Name in the code | The computers |
| --- | --- | --- |
| Lay a bridge (the spans worked out as he draws the line) | `spanPlan` | Never lay one: nothing in their brain asks for a bridge |
| Hire at a camp (Drifters, mercenaries) | `hire` | Never hire |
| Gift or bribe a wild group | `giveGift` | Never |
| Pay a ransom for prisoners | `payRansom` | Never |
| Debase the coin | `debase` | Never |
| Sell in bulk at the Market | `bulkPay` | Trade lot by lot only |
| Ring the bell: Gather, Garrison, Shelter; All clear | `alarm`, `allClear` | No bell. Their villagers shelter one by one when a foe is near; since v175 their archers man the towers |
| Prep: board up the town | `prep` | Never |
| Replant a stump, replant all | `replant`, `replantAll` | Never |
| Order a hunt | `hunt` | Their villagers take game as food like any other find |
| Send villagers to fish from the shore, or to work the ice | `shoreFish` | Fish from the shore only when no other food is in reach; never work the ice (RULINGS, v175) |
| Draw a wall as a line, seal a gap | `wallLine`, `lay`, `sealPath` | Lay their own ring by their own plan |
| Cancel a building and take the refund | `cancel`, `refund` | Never cancel |
| The Steward's hands: move idle workers to what is short | `stewNow` and its readers | Their own brain does this every thought |
| Force tribute, cut ties with a vassal | `forceTribute`, `breakTies` | Never, by v175's design |
| Make an ally a vassal (Overlord) | `offerOverlord` | Never: tried in v175's first check and taken out (RULINGS) |
| Defend: send soldiers at whoever is striking his things | `defend` | Their idle soldiers answer a cry near them; since v175 they post guards on a raided building |
| Escort a caravan | `guard` | Never |
| Attack one tapped target, or a boxed group as one | `order`, `group`, `tend`, `aimed`, `callOff` | They send waves at a building and fight what they meet |
| Hold, Hold after the march, Re-form, Rally broken men | `hold`, `holdAfter`, `reform`, `rally` | Never give these; their men form up at home by the same rule as his |

## 3. Only the computers do these (he has no button for them)

41 functions; most are their sums (odds, needs, routes). The acts:

| What they do | Name in the code | He |
| --- | --- | --- |
| Lay a Dock by the nearest sea by themselves | `seaDock` | Places his own |
| Send a whole wave at a mark, and call it back | `attack`, `recall` | Orders his army by the War card |
| Break through a wall when there is no way round | `wallTo` | Taps the wall himself |
| Send help to an ally's town | `sendHelp` | Has no "send help" tile |
| Declare war with notice, ask peace, ask an alliance | `declareWar` and the envoy's own | Does the same from Relations, by other functions |
| Send a war boat at the nearest foe's boat or Dock | `boatAt` | Taps a target with the boat picked |
| Muster a counter to what the foe fields | `muster` | Musters from each building's own tile |

## What the sweep cannot say

- Whether an ability works. It says who calls a function, not what happens when it runs.
- Anything inside the 126 that run by themselves (fire, plague, camps, supply, schooling, regard, interest, the vassal's dues). Those were sorted by feature on Nov 20 and Nov 27 (RULINGS: keep, cut and park).
- The drawing file and the menu file, beyond the few named above: they are not rules.

## His calls, if he wants to make them

1. Part 1: cut the old battalion pieces he already ruled out (`reinforce`, `reinforcePlan`, `lack`, `cycle`) and the leftovers, or leave them. By his rule they stay until he says.
2. Part 1: buttons for `everyHome` (recall all), `raiseTo` (upgrade in place) and `boxCut` (clear a box), or not.
3. Part 2: which of these the computers should learn next. Claude's order, by what changes a match most: bridges, hiring, escorts for caravans, the bulk sale.
