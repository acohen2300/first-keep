# First Keep to-do list

Saved Saturday, December 19, 2026, 9:00 am. It holds everything open and not done: 77 items raised since v193, the last build, and 74 older ones carried over from the project's notes. Nothing has been built since v193, and nothing gets built until you say "build".

Items 1 to 30 keep the numbers I gave you on December 18. Parts 13 and 14 are copied from notes written at the time and I have not re-checked them, so a few may already be fixed.

## 1. Your 30 items from playing v193

**Buttons and cards**

1. Train button: the green border starts full and empties clockwise. The unit pops out when it is gone.
2. Queue and research: one colour scheme. The receding lines look sloppy.
3. Cost colour: strong red when far short, fading to white at exactly affordable, then deepening green. It should visibly tick. Today white shows too early and neither side ticks.

**Economy**

4. Workers stay on the farms you build and don't leave for berries.
5. Mill bonus: farms near the Mill give about 15% more, with a glow so you can see it.
6. Pasture places one after another like the Farm. Check that the Foundry, Mint and Quarry do too.
7. A second building picked right after placing one keeps its ghost.
8. Mass dismiss. You removed 38 villagers by hand in the 250-minute match.
9. Demolish a second Town Center. Today the game refuses any building with a seat.
10. A way to garrison villagers under attack that is easy to find.

**War**

11. Hold as sticky as it used to be.
12. Formations that form fast, stay tight and look different: diamond, wedge, square, shield wall, crescent.
13. Bigger fire on arrow volleys, and fire from trebuchets, gun towers and ship cannon.
14. Ships: a dashed path line, war boats that attack war boats on their own, Hold, and clear grouping.
15. A walking line that trails behind the unit, coloured by what slows it: brown for mud, green uphill, darker green downhill.
16. Upgrade lines fixed on history. My proposal: each line upgrades only within itself, and reaching a new age unlocks research but no longer converts units. Today a Halberdier turns back into a Swordsman at the next age.
17. The giant dotted white ring around a group. It is almost certainly the order marker drawn too large.

**Look**

18. Units too detailed. The new art answers this.
19. The walk is a mirror flip. The new art answers this, with new walking code (item 62).
20. Trees flicker when you zoom.
21. Dock too small. It is 60% larger in the mock-up.
22. Early buildings beige and dull. The nine new early buildings answer this.
23. Gun tower squat. A tall one is drawn.

**From your two match logs**

24. Villagers quitting with "nowhere to carry the load". In the 95-minute match, 17 to 30 food villagers at a time in minutes 47 to 55, right after you reached the Gunpowder age. In the 250-minute match, iron villagers 14 times in minutes 59 to 75. The cause is not found yet.
25. Computers drown their soldiers and never build bridges. 136 drowned in the 95-minute match, 40 in the 250-minute one.
26. Nobody reached the last age. All four sides were in Gunpowder by minute 40 of the 250-minute match and stayed there for 210 minutes. This is explained, and I was wrong to call it a mystery: the last age needs a year with no two living sides at war, and the rivals never make peace. You parked that on November 30. It stays unreachable until that rule changes. You ended with about 100,000 stone, 55,000 gold and 24,000 food unspent.
27. Refusals. "No room: build a dwelling" 63 times in one match and 73 in the other. "That line is full" 33 and 47 times.
28. Slow frames in snow, about a quarter of a second each at minutes 172 to 174, all of it drawing. Three stalls of about half a second at minutes 184, 229 and 240 that were neither drawing nor rules. Saving is the suspect.

**Also**

29. Trees taller than the Town Center, and treetops hide villagers.
30. Eleven research names are clipped at the sides of their cells (Elephant armour, Armed caravans and others).

## 2. Other open points from v193

31. The end-of-match words call the Town Center "your keep".
32. Evergreen trees don't change through autumn. Their autumn drawings were set aside.
33. The conifer stump picture is not placed.
34. The soft dark patch under each tree. It stops trunks looking as if they grow out of the tree in front. Keep or drop is your call.
35. Whether the side blue should be darker. Your call.
36. Arrows, shots, water and ground are still drawn by code, not from pictures. Item 13 depends on this.

## 3. Rulings and ideas from December 18 and 19

37. War boat in three steps, ruled December 19: the longship, then the first gunship (one sail, three guns), then the upgraded gunship (three sails, four guns). The game needs a research for each step.
38. Mill roof in dark wood, ruled December 18. Done in the picture. It goes in with the buildings.
39. Herdsman, parked December 19. A unit with a small herd of cattle that follows him, as a mobile pasture, so people have meat. Your version: dearer up front, cheaper in the long run because people stay full longer and work harder. My version: dearer and less food than a Farm, but meat-fed people work and fight about 10% better. Not ruled. No art asked for.

## 4. Rival mode

Design only. The build steps are items 40 to 43.

- You pick Rival at setup. Side 1 is the Champion: it plays like the best computer of the game before. Side 2 is the Mirror: it plays like you. Side 3 is the Counter: it plays to beat how you play. No side cheats.
- Play log: a second log that records only decisions, yours and every computer's. The last three matches are kept, tagged by map.
- Playbook: a permanent set of lessons that updates itself. Each lesson is a fact with a tally of times tried and times it worked. Old results fade. It keeps one line of history per match, can be read in the game, goes out with the shared log, and can be reset. It ships with a starter set.
- Briefing: before a Rival match each side reads the playbook and picks its plan. You see what they learned about you, not their plan. About one choice in four is an experiment.

My additions, not yours until you take them:

- Habits are learned from every match in any mode. Only Rival mode uses them.
- Until three games are on record, the Mirror and the Counter play as normal computers.
- "Best computer" means the one that lasted longest, with score as the tie-break.
- The reading is instant. You said it takes a minute.

Limits: it lives in that browser on that phone, it only learns the kinds of lesson it is taught to look for, and the counters are hand-written.

40. The play log and the playbook page.
41. The Champion and the briefing.
42. The Counter.
43. The Mirror. It needs computers that can bridge and cross water first (item 25).

## 5. Art from Gemini

In hand and saved at https://github.com/acohen2300/first-keep/tree/gemini-art : the 9 early buildings, the 40 later ones, the 5 traps, 49 kinds of unit, the walls, gate and palisade, the fields, and the bridge in wood and in stone.

44. The bridge pieces at the game's angle arrived on December 19. I mirror them for the other direction and repeat the middle to cross wide water.
45. The Rider scout and each civilisation's elite unit have no picture of their own. Decide whether to ask for them.

## 6. Work on the pictures, on my side

46. Cut every sheet into frames: crop the name labels, clear the faint haze, and line the frames up by the feet.
47. Size everything against the Villager and the Town Center. The Pikeman and the riders go by body, the Horseman comes up to match the other riders, the tall towers come down, and the Dock goes up 60%.
48. Level the blue to one shade. It runs from royal blue to sky blue across the sheets.
49. Darken the Vagabonds' near-white robe. Your call, December 19.
50. Darken and warm the near-white Quarry.
51. Thin the camp wagon's heavy outline and the upgraded gunship's fine rigging.
52. Make the wheels turn on the engines and wagons. Their Move strips barely change.
53. Check that the Caltrops and the Net show on dark grass.
54. Build the wall and palisade joins from the straight piece, the corner tower and the gate, mirrored for the other direction. The game uses sixteen joins each. If they don't join cleanly, that is one more Gemini ask.
55. Fit the fields: the Farm by season, the Tree farm in two stages, and the Pasture with sheep added to match its flock.
56. Match each sheet to its game unit and rank: Hoplite, Pikeman, Halberdier, Man-at-arms, Longbowman, Musketeer, Horseman and Knight are the researched ranks. Two sheets came without a name: I'm reading the bronze swordsman as the first Swordsman and the helmeted archer as the Longbowman.
57. A mock-up at game size of a Medieval town and a mixed army, for your eye before the build. Offered twice, not answered.
58. Optional: a dirt patch under the Market.
59. Keep the GitHub branch current as art changes.

## 7. New code the art needs

60. Side colour on buildings. The game recolours blue per player on units only. The early House walls and Dock planks carry a faint blue that must be left alone.
61. Buildings change look at Medieval today. Check every new picture lands on the right building and age, the Tower's four looks included.
62. Play five walk frames and four attack or work frames. The game plays two walk pictures and one work picture today. This is the biggest cost of the new units.
63. The job strips: carry, chop, mine, build and farm for both Villagers, chop for the Pioneer, and tend for the Priest and Medic.
64. The action strips: the Ferry's ramp, the Fishing boat's net and the Siege tower's ramp.
65. Units with no attack strip: Wayfarer, Envoy, Caravan, camp wagon, Deer and Bison. Confirm in the code that none of them ever attacks.
66. The flash and smoke are drawn into the firing frames of the Musketeer, Arquebusier, Bombard and gunships. Make sure the game doesn't draw its own on top.
67. Page weight. v193 is 6.3 MB, up from 3.6 MB for v192, and every extra frame adds to it. Measure the new page and its load time.
68. Picture memory on the phone. Your v187 log showed the picture store already full. More frames make that worse.

## 8. Owed and to investigate

69. The full upgrade-line table for item 16, before anything is built. It also settles whether two near-identical Archers are a problem.
70. A code read of items 1 to 30, to sort what is broken from what was never built. Say "look". It covers Hold (item 11) and the dotted ring (item 17).
71. Items 24 and 28 need their cause found before they can be fixed.
72. "jsel 41 of 104" among the refusals in the log is unexplained.
73. Rival mode written up as a one-page plan, if you want it.

## 9. Never checked

74. I have never tried any build on a real phone. Only you have.
75. Gemini's history citations are unverified. That matters only if its text goes into the game.
76. Gemini told you the pictures are free to use. I haven't read the terms for the Gemini plan you're on, and purely AI-made pictures probably can't be copyrighted in the US. Have a lawyer look before you sell the game.

## 10. Raised after the list was first sent

77. Walls and bridges that run straight across or straight up the screen come out stepped and "look stupid". The map is turned, so a straight line on your phone is a diagonal in the game. It has three parts:
   - Art: a wall, palisade, gate and bridge drawn for a run straight across the screen and for a run straight up it. The side-view bridges Gemini drew earlier already fit the run across.
   - A code read: how a diagonal run of wall is stored, and whether anything can slip through the steps.
   - Drawing: the game picks the straight piece when a run goes that way.

## 11. Ruled by you before v193 and not built

These are your answers of December 15 to the whole open list.

78. The map build: homes moved in from the corners, the coast varied, and the Throne and citadel in the middle with the Natives and their traps.
79. Rivals that go round walls, bring siege to walls and build walls of their own. Your words: "They aren't trying really to beat me."
80. The market and trade routes: trace what broke, mock it up, then rebuild. You asked what happened to the busy market, and I have not traced it.
81. Garrison and Shelter, with boarding up. Shelter and Prep have had no button since November 26. Item 10 is part of this.
82. The sea, one system a build: wind and waves; loading, buoyancy and sinking; storms; fog and night; fire on boats; towers and guns against boats; pirates and taking a boat.
83. A computer may make you its vassal. It needs a rule sheet and a card.
84. Work on the ice gets a card to choose between boring holes and flooding.
85. Snow on the ground by real accumulation and melt, and men seen falling on ice. It needs sources.
86. Cards for the Priest, the Medic and the Spy, with the spy by night and what a spy may damage.
87. The training line, and men breaking in bulk.
88. Food by kind: fish, grain and meat kept apart, with variety. A proposal comes to you first. The Herdsman (item 39) belongs with it.
89. Five parked lines, numbered 29 to 33 on the December 14 list, and "the shares". Your answer was "if I parked it I want it". The notes kept your answer but not the lines, so I have to pull them from that chat.

## 12. Waiting on your word from before v193

90. Dismiss for a soldier. The War card has no free box. My offer was the Form tile in two halves, and you said "Not sure." Item 8 is the villagers' side of this.
91. The reach tech: show the enemy archers' reach, or drop it. You said you don't remember it.
92. Defend: one cell for both of its uses or two, and the ring's colour.
93. Whether Hold is too loose, and how big the detachment that answers an attack should be. Item 11 is part of this.
94. Whether Defend, Retreat, Fall back and the shield wall keep Hold.
95. The formation page, which you said on November 26 you would design. Item 12 is part of this.
96. The last age (item 26): change the peace rule, or leave it parked.
97. The clock: longer days, seasons and years. You ruled it on November 19 and then called it "too complex for now".
98. A cut list for a 1.0. I offered it on December 14.
99. Sending logs from other players. Your words: "We aren't ready yet."
100. The ending. Your words: it can wait.
101. Your hundred small complaints, dropped for now on your word. Three are written down: the controller's second row is too thin, three colours show during research (item 2), and the see-through buttons are too light.

## 13. Known gaps recorded under each build, v161 to v192

Not re-checked.

102. A small building straight behind a tall one is covered and can't be tapped. The new tall towers make this more likely.
103. Pictures don't carry rank marks, snow on roofs, lit windows or a style per civilisation.
104. The hitch about once a minute, and pictures being made a second time (your v187 log). It goes with item 68.
105. Sound: nobody has listened to the eight sounds; sound dies after a phone call and comes back at random; hunger, famine, a rout and spoiled food have no sound.
106. Two tiles are called Random on the Start sheet.
107. The long Islands test match ends before it proves any play.
108. The formula check's findings: one law's text still counts wind in the pace; one villager rule is not a number; fifteen laws are named by no number; the coast law is rougher than it says. Tracing each law to its line of code was never done.
109. Floating words: none for wind, an enemy ambush, villagers or boats, and no remedy beside the word.
110. Paths that weigh slope and danger, for you and for the rivals. A rival that always strikes the Town Center. Two villagers found standing and waiting.
111. A line round a group that is ordered but not picked, and the shimmer.
112. War boats are not part of the army: no formation, no place on the War card. They don't chase, ram or board, their strength is untuned, and the computers send them one at a time. Item 14 is part of this.
113. Boats have no flag of their own, a frozen boat can't be cut free, and the computers don't escort ferries or guard their shores.
114. The Islands map has no trade stops or natives' camps and comes in one shape.
115. The computers have never played a long match on Rivers or Plains. There is no Desert map.
116. A river's open water has a stepped edge. Bridges, fish and roads were not re-tuned for the wider rivers.
117. The first frame after a zoom is still slow.
118. Stepped grass beside water, and square window lights.
119. The sinkhole's crack is faint. Firelight at night asks for pictures beyond the screen. Four tallies of earning and spending are read by nothing.
120. Snow on trees: the rates and the three steps are yours to tune.
121. Ice: a research to gate flooding, or none. Plank mats over weak ice need a sourced number. The computers don't work the ice.
122. Vassals: no ring on a rival's guarded building.
123. The Train tile doesn't show pace, and it rounds, so 1.5 damage reads as 2.
124. The Dock's price.
125. Nineteen functions that nothing calls, and the rest of the unsorted functions.
126. The trap code runs but nothing lays a trap until the Natives exist. It goes with item 78.

## 14. Oldest notes, from November

Not re-checked. Some of these are balance calls and some may be fixed.

127. Rivals went over the people cap.
128. Warnings don't reach you. You never opened the news feed in a 155-minute match.
129. Upkeep took about 70% of income at a full army, and you starved holding 13,900 stone.
130. A rival sat on huge stores with no goal. The computers don't sell surplus or try new things.
131. Your Mints may turn stone into gold you don't need.
132. Easy is too easy.
133. The alarm sends the whole town into hiding for one raid on one camp.
134. Groups break at about 30% losses, and archer-heavy armies broke in every fight.
135. Archers strike spearmen twice as hard. Your call.
136. The computers never board up or ring the alarm.
137. A wall that ends at a wood can be walked round through the trees.
138. The colour talk: what red, green, blue, gold and cream mean, the white outlines on boxes, and text sizes. Items 2 and 3 are part of this.
139. "Tap to move and they don't move." Never reproduced.
140. Tapping one of your own soldiers while giving an order changes the pick.
141. A soldier whose chase finds no way drops his target and stands.
142. The computers place fields against any building.
143. A villager sent to a find runs from robbers there and goes back, over and over.
144. The workplace flag's place and size.
145. Three calls from November 22: the season rhythm, a forward base, and Idle pulling a posted group.
146. A test that plays your side through every age, building, unit, card and button.
147. Looked-up values waiting for your call: wading depth, wolf packs of about six, mortar's frost line, the boar's weight, the day's temperature swing, the winter low, and what a unit of food weighs.
148. Zeal and priests: "to be fixed, not the priority".
149. From the November audit: the follow camera, the small map, Charge and the Trade post to keep and fix; Gift to build or remove; a camera snap to idle soldiers; how long an undefended player should last on each difficulty; outlaws and natives only ever fight you.
150. Muster redesigned: one per class, in that class's building.
151. Crowns, parked.

## Calls that are yours

- "Build", and for what.
- One build or several. I proposed three: fixes that need no ruling, then the new buildings, then the new units.
- The red roof on about 28 of the 40 later buildings. I'm treating your silence as a yes.
- Buildings with only one picture (Range, Stable, Temple, School, Store and others) will stand red-roofed beside the thatched early town until you reach Medieval. Leave it, or ask Gemini for early looks.
- The upgrade table (item 69), once I send it.
- Formations (item 12), the Mill bonus (item 5) and ship rules (item 14) need their design settled.
- Whether the Spy may look like a villager.
- Whether the drawn muzzle flash stays. I'd keep it.
- Whether traps show a side colour. They have none now.
- Nobody is aboard the boats or pushing the engines, and the camp wagon has no driver. I'd leave it.
- The tree shadow (item 34) and the side blue (item 35).
- Rival mode: my additions in part 4, and where it sits in the order.
- The Herdsman (item 39): a productivity bonus or cheaper upkeep, and when.
- The GitHub branch is public, so anyone who finds it can download the originals. Keep it or delete it.

## Today's 12 hours, as I'd spend them

Each build gets its own link. A build that fails its check is skipped and reported, as on the night of December 13. Each check takes about 75 minutes, so 12 hours is about five builds. It is not the whole list.

1. v194, the fixes that need no ruling: items 1, 3, 4, 6, 7, 8, 9, 11, 20, 24, 30 and 31.
2. v195, the new buildings, walls, fields and bridges, with side colour: items 21, 22, 23, 38, 44, 54, 55, 60 and 61.
3. v196, the new units with real walk frames, and the three-step War boat: items 18, 19, 37 and 62 to 66.
4. v197, the walking line (item 15) and the ships (item 14).
5. v198, the upgrade lines (item 16) and the Mill bonus (item 5).

Not today: Rival mode, the map build, the sea, the market, garrison, formations and straight walls. Straight walls wait for Gemini's pieces.

Where a build needs a call you haven't made, I'll use these and say so in the notes:

- Red roofs stay.
- Upgrade lines follow my proposal in item 16. You told me to sort it out by history.
- Mass dismiss works from the Villager card on everyone picked.
- The Mill bonus is 15% for farms within a few tiles, with a glow.
- The War boat's two upgrades get researches at the Dock, named by me.

## The order for everything

1. Fixes that need no ruling: items 1, 3, 4, 6, 7, 8, 9, 11, 20, 24, 30 and 31.
2. The new buildings, walls and fields, with side colour: items 21, 22, 23, 38, 54, 55, 60 and 61.
3. The new units, with real walk frames and the three-step War boat: items 18, 19, 37 and 62 to 66.
4. The rest as you rule on each: items 2, 5, 10, 12 to 17, 25 to 29, 32 to 36 and 77, then Rival mode, then parts 11 to 14.
