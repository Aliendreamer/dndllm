# Notes: 5etools-documents

## 6.2 Real build (2026-12-06)

`dndllm 5etools build` on 5etools v2.28.0 (`sources/5etools`): 4 s, 123 sources mapped, 36 skipped.
No markup left ("{@" or JSON fragments) in any document. Warnings started at 8 tags in 20 documents
(skillCheck, ability, savingThrow, crochet, creatureFluff, coinflip, subclass, 5etoolsAudio);
all 8 are now rendered, and the warning list is empty. Hold-outs: val 400 / 19,866 = 2.0%,
quiz 988 = 5.0%. Token counts are estimates (characters / 4).

```text
dndllm 5etools build → data/dnd_5etools (token counts are estimates: characters / 4)
  documents 19,866, 7.13M tokens: train 18,478, quiz 988 (trained on, no Q&A), val 400 (held out)
  by book kind:
    adventure                    16,469 docs    5.93M
    setting                       1,648 docs  627.02k
    supplement                      981 docs  376.57k
    extra                           768 docs  201.96k
  by setting:
    Forgotten Realms              9,701 docs    3.67M
    Multiverse                    5,426 docs    1.73M
    Greyhawk                      1,064 docs  365.59k
    Ravenloft                       726 docs  230.63k
    Feywild                         424 docs  204.64k
    Planescape                      540 docs  176.67k
    Exandria                        401 docs  170.35k
    Dragonlance                     490 docs  156.65k
    Theros                          242 docs  121.37k
    Spelljammer                     299 docs  110.31k
    Eberron                         146 docs   55.83k
    Stranger Things                 135 docs   42.04k
    Ixalan                           33 docs   18.63k
    Lorwyn                           51 docs   15.80k
    Dominaria                        59 docs   15.23k
    Innistrad                        46 docs   14.12k
    Ravnica                          22 docs    9.38k
    Minecraft                        33 docs    6.90k
    Kaladesh                          9 docs    6.47k
    Amonkhet                          8 docs    5.39k
    Zendikar                          7 docs    2.89k
    Eldraine                          4 docs    2.03k
  by source edition:
    2014                         18,005 docs    6.49M
    2024                          1,861 docs  646.07k
  by source:
    PS-Z         Plane Shift: Zendikar                    setting        7 docs    2.89k | train 7, quiz 0, val 0
    PS-I         Plane Shift: Innistrad                   setting       46 docs   14.12k | train 43, quiz 2, val 1 | empty 3, duplicates 1
    AL           Adventurers League                       extra         12 docs    4.13k | train 11, quiz 1, val 0
    VGM          Volo's Guide to Monsters                 supplement   223 docs  106.40k | train 208, quiz 11, val 4 | empty 11, cut for size 21
    PS-K         Plane Shift: Kaladesh                    setting        9 docs    6.47k | train 9, quiz 0, val 0 | empty 1
    PS-A         Plane Shift: Amonkhet                    setting        8 docs    5.39k | train 8, quiz 0, val 0
    OGA          One Grung Above                          supplement     7 docs    1.49k | train 7, quiz 0, val 0
    PS-X         Plane Shift: Ixalan                      setting       14 docs   11.65k | train 13, quiz 1, val 0 | empty 2
    PS-D         Plane Shift: Dominaria                   setting       59 docs   15.23k | train 55, quiz 3, val 1
    SAC          Sage Advice Compendium (2014)            extra        111 docs   34.60k | train 103, quiz 6, val 2 | cut for size 4
    AI           Acquisitions Incorporated                supplement   189 docs   78.98k | train 176, quiz 9, val 4 | cut for size 10
    AWM          Adventure with Muk                       extra         23 docs    4.40k | train 22, quiz 1, val 0 | empty 1
    MOT          Mythic Odysseys of Theros                setting      218 docs  109.33k | train 203, quiz 11, val 4 | cut for size 4
    HF           Heroes' Feast                            extra        109 docs   34.36k | train 102, quiz 5, val 2 | empty 6
    MGELFT       Muk's Guide to Everything He Learned Fro supplement    16 docs    3.66k | train 15, quiz 1, val 0 | empty 2
    DoD          Domains of Delight                       supplement    38 docs   15.86k | train 35, quiz 2, val 1 | empty 3, cut for size 1
    MaBJoV       Minsc and Boo's Journal of Villainy      supplement   105 docs   32.11k | train 98, quiz 5, val 2 | empty 8
    TD           Tarot Deck                               extra         29 docs    6.25k | train 27, quiz 1, val 1
    AAG          Astral Adventurer's Guide                setting       47 docs   15.93k | train 44, quiz 2, val 1 | empty 1
    BAM          Boo's Astral Menagerie                   setting        9 docs    4.04k | train 9, quiz 0, val 0
    HAT-TG       Thieves' Gallery                         supplement     4 docs      484 | train 4, quiz 0, val 0
    MCV4EC       Monstrous Compendium Volume 4: Eldraine  supplement     4 docs    2.03k | train 4, quiz 0, val 0
    MPP          Morte's Planar Parade                    setting       43 docs   10.91k | train 40, quiz 2, val 1
    SatO         Sigil and the Outlands                   setting      284 docs   75.03k | train 264, quiz 14, val 6 | empty 1, cut for size 23
    AATM         Adventure Atlas: The Mortuary            supplement    25 docs    9.93k | train 24, quiz 1, val 0 | cut for size 1
    HFFotM       Heroes' Feast Flavors of the Multiverse  extra        100 docs   40.65k | train 93, quiz 5, val 2 | empty 12
    BMT          The Book of Many Things                  supplement   331 docs  115.63k | train 307, quiz 17, val 7 | cut for size 8
    DMTCRG       The Deck of Many Things: Card Reference  extra        220 docs   29.64k | train 205, quiz 11, val 4 | empty 68
    PaF          Puncheons and Flagons                    extra         90 docs   24.77k | train 84, quiz 4, val 2 | empty 8
    XSAC         Sage Advice Compendium (2025)            extra         41 docs   16.35k | train 38, quiz 2, val 1 | duplicates 1
    ABH          Astarion's Book of Hungers               supplement    39 docs   10.01k | train 36, quiz 2, val 1 | cut for size 1
    FRAiF        Forgotten Realms: Adventures in Faerûn   setting      428 docs  173.57k | train 398, quiz 21, val 9 | empty 1, cut for size 20
    FRHoF        Forgotten Realms: Heroes of Faerûn       setting      217 docs   93.39k | train 202, quiz 11, val 4 | empty 1, cut for size 11
    NF           Netheril's Fall                          setting       76 docs   23.72k | train 70, quiz 4, val 2 | duplicates 1, cut for size 2
    LFL          Lorwyn: First Light                      setting       51 docs   15.80k | train 47, quiz 3, val 1
    EFA          Eberron: Forge of the Artificer          setting      132 docs   49.58k | train 122, quiz 7, val 3 | empty 1, cut for size 2
    CaBoMP       Crochet: A Book of Many Patterns         extra         33 docs    6.80k | train 30, quiz 2, val 1 | empty 1
    LMoP         Lost Mine of Phandelver                  adventure    284 docs   59.00k | train 264, quiz 14, val 6 | cut for size 1
    HotDQ        Hoard of the Dragon Queen                adventure    322 docs  122.28k | train 300, quiz 16, val 6 | empty 11, cut for size 6
    RoT          Rise of Tiamat                           adventure    230 docs   86.93k | train 213, quiz 12, val 5 | empty 9, duplicates 76, cut for size 12
    PotA         Princes of the Apocalypse                adventure    602 docs  218.91k | train 560, quiz 30, val 12 | cut for size 17
    OotA         Out of the Abyss                         adventure    688 docs  253.57k | train 640, quiz 34, val 14 | cut for size 13
    CoS          Curse of Strahd                          adventure    726 docs  230.63k | train 675, quiz 36, val 15 | empty 6, cut for size 11
    SKT          Storm King's Thunder                     adventure    707 docs  277.20k | train 658, quiz 35, val 14 | empty 3, duplicates 2, cut for size 26
    TftYP-AtG    Tales from the Yawning Portal: Against t adventure    230 docs   59.19k | train 213, quiz 12, val 5 | cut for size 1
    TftYP-DiT    Tales from the Yawning Portal: Dead in T adventure    101 docs   60.40k | train 94, quiz 5, val 2 | duplicates 26, cut for size 10
    TftYP-TFoF   Tales from the Yawning Portal: The Forge adventure     77 docs   31.29k | train 71, quiz 4, val 2 | duplicates 25, cut for size 1
    TftYP-THSoT  Tales from the Yawning Portal: The Hidde adventure     71 docs   39.40k | train 66, quiz 4, val 1 | duplicates 26, cut for size 2
    TftYP-TSC    Tales from the Yawning Portal: The Sunle adventure     77 docs   28.29k | train 71, quiz 4, val 2 | empty 1, duplicates 25, cut for size 1
    TftYP-ToH    Tales from the Yawning Portal: Tomb of H adventure     49 docs   23.57k | train 46, quiz 2, val 1 | duplicates 10
    TftYP-WPM    Tales from the Yawning Portal: White Plu adventure     34 docs   12.86k | train 31, quiz 2, val 1 | duplicates 27
    ToA          Tomb of Annihilation                     adventure    503 docs  239.37k | train 468, quiz 25, val 10 | empty 25, cut for size 28
    TTP          The Tortle Package                       adventure     88 docs   23.01k | train 82, quiz 4, val 2 | empty 1
    TLK          The Lost Kenku                           adventure     20 docs    4.99k | train 19, quiz 1, val 0 | empty 1
    XMtS         X Marks the Spot                         adventure     19 docs    6.99k | train 18, quiz 1, val 0 | empty 1
    WDH          Waterdeep: Dragon Heist                  adventure    637 docs  215.08k | train 592, quiz 32, val 13 | empty 13, cut for size 17
    LLK          Lost Laboratory of Kwalish               adventure     66 docs   44.37k | train 62, quiz 3, val 1 | empty 1, cut for size 1
    WDMM         Waterdeep: Dungeon of the Mad Mage       adventure  1,096 docs  393.51k | train 1,019, quiz 55, val 22 | empty 3, cut for size 23
    AZfyT        A Zib for Your Thoughts                  adventure     22 docs    9.38k | train 21, quiz 1, val 0 | empty 5
    GoS          Ghosts of Saltmarsh                      adventure    639 docs  218.64k | train 594, quiz 32, val 13 | empty 1, duplicates 3, cut for size 33
    HftT         Hunt for the Thessalhydra                adventure     20 docs    6.48k | train 19, quiz 1, val 0
    OoW          The Orrery of the Wanderer               adventure     84 docs  142.44k | train 78, quiz 4, val 2 | duplicates 1
    DIP          Essentials Kit: Dragon of Icespire Peak  adventure    269 docs   62.31k | train 251, quiz 13, val 5 | cut for size 7
    DC           Essentials Kit: Divine Contention        adventure    177 docs   39.79k | train 164, quiz 9, val 4 | cut for size 4
    SDW          Essentials Kit: Sleeping Dragon's Wake   adventure    122 docs   32.07k | train 114, quiz 6, val 2 | duplicates 26, cut for size 4
    SLW          Essentials Kit: Storm Lord's Wrath       adventure    128 docs   38.82k | train 119, quiz 6, val 3 | duplicates 18, cut for size 1
    BGDIA        Baldur's Gate: Descent Into Avernus      adventure    545 docs  218.58k | train 507, quiz 27, val 11 | empty 1, cut for size 19
    LR           Locathah Rising                          adventure     27 docs   14.16k | train 25, quiz 1, val 1
    IMR          Infernal Machine Rebuild                 adventure    180 docs   60.55k | train 167, quiz 9, val 4 | cut for size 2
    MOT-NSS      Theros: No Silent Secret                 adventure     24 docs   12.04k | train 23, quiz 1, val 0 | duplicates 1, cut for size 1
    IDRotF       Icewind Dale: Rime of the Frostmaiden    adventure    758 docs  271.79k | train 705, quiz 38, val 15 | empty 4, duplicates 1, cut for size 56
    CM           Candlekeep Mysteries                     adventure    538 docs  204.04k | train 500, quiz 27, val 11 | empty 1, cut for size 30
    RtG          Return to the Glory                      adventure    106 docs   29.20k | train 99, quiz 5, val 2 | empty 3, duplicates 1, cut for size 6
    AitFR-ISF    Adventures in the Forgotten Realms: In S adventure     42 docs   10.64k | train 39, quiz 2, val 1
    AitFR-THP    Adventures in the Forgotten Realms: The  adventure     40 docs   10.14k | train 37, quiz 2, val 1
    AitFR-AVT    Adventures in the Forgotten Realms: A Ve adventure     30 docs    7.50k | train 27, quiz 2, val 1 | empty 1
    AitFR-DN     Adventures in the Forgotten Realms: Deep adventure     29 docs    8.85k | train 27, quiz 1, val 1 | duplicates 1
    AitFR-FCD    Adventures in the Forgotten Realms: From adventure     30 docs    7.87k | train 27, quiz 2, val 1 | empty 1, duplicates 1
    NRH-ASS      NERDS Restoring Harmony: A Sticky Situat adventure     15 docs    4.10k | train 14, quiz 1, val 0 | empty 1
    NRH-AT       NERDS Restoring Harmony: Adventure Toget adventure     18 docs    5.83k | train 17, quiz 1, val 0 | empty 1, duplicates 2
    NRH-AVitW    NERDS Restoring Harmony: A Voice in the  adventure     22 docs    5.11k | train 21, quiz 1, val 0 | empty 1, duplicates 4
    NRH-AWoL     NERDS Restoring Harmony: A Web of Lies   adventure     10 docs    2.79k | train 10, quiz 0, val 0 | empty 1, duplicates 4
    NRH-CoI      NERDS Restoring Harmony: Circus of Illus adventure     14 docs    4.69k | train 13, quiz 1, val 0 | empty 1, duplicates 5, cut for size 1
    NRH-TCMC     NERDS Restoring Harmony: The Candy Mount adventure     24 docs    5.83k | train 23, quiz 1, val 0 | empty 1, duplicates 5, cut for size 1
    NRH-TLT      NERDS Restoring Harmony: The Lost Tomb   adventure     13 docs    4.17k | train 12, quiz 1, val 0 | empty 1, duplicates 5
    WBtW         The Wild Beyond the Witchlight           adventure    386 docs  188.78k | train 359, quiz 19, val 8 | empty 2, cut for size 28
    CRCotN       Critical Role: Call of the Netherdeep    adventure    401 docs  170.35k | train 373, quiz 20, val 8 | empty 5, duplicates 2, cut for size 29
    JttRC        Journeys through the Radiant Citadel     adventure    547 docs  204.45k | train 509, quiz 27, val 11 | cut for size 13
    DoSI         Dragons of Stormwreck Isle               adventure    111 docs   37.35k | train 103, quiz 6, val 2 | duplicates 1, cut for size 6
    SjA          Spelljammer Academy                      adventure    104 docs   38.39k | train 97, quiz 5, val 2 | empty 7, cut for size 1
    LoX          Light of Xaryxis                         adventure    139 docs   51.96k | train 129, quiz 7, val 3 | empty 4, cut for size 7
    DSotDQ       Dragonlance: Shadow of the Dragon Queen  adventure    490 docs  156.65k | train 456, quiz 24, val 10 | empty 1, duplicates 1, cut for size 22
    KftGV        Keys from the Golden Vault               adventure    555 docs  166.34k | train 516, quiz 28, val 11 | duplicates 2, cut for size 16
    GotSF        Giants of the Star Forge                 adventure     23 docs    8.26k | train 22, quiz 1, val 0 | cut for size 1
    PaBTSO       Phandelver and Below: The Shattered Obel adventure    395 docs  156.60k | train 367, quiz 20, val 8 | empty 1, duplicates 6, cut for size 16
    LK           Lightning Keep                           adventure     33 docs    6.90k | train 30, quiz 2, val 1 | cut for size 1
    ToFW         Turn of Fortune's Wheel                  adventure    188 docs   80.79k | train 175, quiz 9, val 4 | empty 1, cut for size 10
    CoA          Chains of Asmodeus                       adventure    447 docs  158.13k | train 416, quiz 22, val 9 | empty 4, cut for size 23
    PiP          Peril in Pinebrook                       adventure     48 docs   13.86k | train 45, quiz 2, val 1 | empty 3, cut for size 1
    HFStCM       Heroes' Feast: Saving the Children's Men adventure     34 docs   10.54k | train 31, quiz 2, val 1 | cut for size 1
    DitLCoT      Descent into the Lost Caverns of Tsojcan adventure     41 docs   11.93k | train 38, quiz 2, val 1 | duplicates 1, cut for size 1
    LRDT         Red Dragon's Tale: A LEGO Adventure      adventure     55 docs   12.13k | train 51, quiz 3, val 1 | empty 1
    VNotEE       Vecna: Nest of the Eldritch Eye          adventure     27 docs    7.05k | train 25, quiz 1, val 1 | cut for size 1
    VEoR         Vecna: Eve of Ruin                       adventure    529 docs  156.47k | train 492, quiz 26, val 11 | duplicates 5, cut for size 12
    QftIS        Quests from the Infinite Staircase       adventure    519 docs  163.51k | train 483, quiz 26, val 10 | duplicates 10, cut for size 21
    UtHftLH      Uni and the Hunt for the Lost Horn       adventure     24 docs    7.10k | train 23, quiz 1, val 0 | cut for size 1
    ScoEE        Scions of Elemental Evil                 adventure     32 docs   10.48k | train 29, quiz 2, val 1 | duplicates 2, cut for size 1
    HBTD         Hold Back The Dead                       adventure     28 docs    6.19k | train 26, quiz 1, val 1 | empty 1, duplicates 1
    BQGT         Borderlands Quest: Goblin Trouble        adventure     23 docs   11.91k | train 22, quiz 1, val 0 | cut for size 1
    DrDe-ACfaS   Dragon Delves: A Copper for a Song       adventure     51 docs   13.91k | train 47, quiz 3, val 1 | empty 1, cut for size 1
    DrDe-BD      Dragon Delves: Baker's Doesn't           adventure     45 docs   11.98k | train 42, quiz 2, val 1 | empty 1, duplicates 15, cut for size 1
    DrDe-BtS     Dragon Delves: Before the Storm          adventure     33 docs    7.99k | train 30, quiz 2, val 1 | empty 1, duplicates 15, cut for size 1
    DrDe-DaS     Dragon Delves: Death at Sunset           adventure     34 docs    8.55k | train 31, quiz 2, val 1 | empty 1, duplicates 15, cut for size 2
    DrDe-DotSC   Dragon Delves: Dragons of the Sandstone  adventure     32 docs    9.74k | train 29, quiz 2, val 1 | empty 1, duplicates 15, cut for size 1
    DrDe-FWtVC   Dragon Delves: For Whom the Void Calls   adventure     37 docs   10.85k | train 34, quiz 2, val 1 | empty 1, duplicates 16, cut for size 2
    DrDe-SD      Dragon Delves: Shivering Death           adventure     29 docs   10.63k | train 27, quiz 1, val 1 | empty 1, duplicates 15, cut for size 1
    DrDe-TDoN    Dragon Delves: The Dragon of Najkir      adventure     60 docs   13.52k | train 56, quiz 3, val 1 | empty 1, duplicates 15, cut for size 2
    DrDe-TFV     Dragon Delves: The Forbidden Vale        adventure     50 docs   16.82k | train 47, quiz 2, val 1 | empty 1, duplicates 15, cut for size 3
    DrDe-TWoO    Dragon Delves: The Will of Orcus         adventure     27 docs    9.06k | train 25, quiz 1, val 1 | empty 1, duplicates 15
    HotB         Heroes of the Borderlands                adventure    171 docs   53.31k | train 159, quiz 9, val 3 | empty 5, cut for size 2
    WttHC        Stranger Things: Welcome to the Hellfire adventure    115 docs   35.56k | train 107, quiz 6, val 2 | empty 6, duplicates 1, cut for size 4
    FRAiF-TLLoL  The Lost Library of Lethchauntos         adventure     39 docs   12.99k | train 36, quiz 2, val 1 | empty 1, duplicates 2, cut for size 2
    FFotR        Fated Flight of the Recluse              adventure     14 docs    6.25k | train 13, quiz 1, val 0 | cut for size 1
  dropped: empty 282, duplicates 468, cut for size 679
  warnings (documents): none
  skipped sources (36):
    PHB          Player's Handbook (2014)                 covered by the canonical entities (configs/dnd.yaml)
    MM           Monster Manual (2014)                    covered by the canonical entities (configs/dnd.yaml)
    DMG          Dungeon Master's Guide (2014)            covered by the canonical entities (configs/dnd.yaml)
    Screen       Dungeon Master's Screen                  DM screen: rules summaries repeated from the core books
    SCAG         Sword Coast Adventurer's Guide           covered by the canonical entities (configs/dnd.yaml)
    XGE          Xanathar's Guide to Everything           covered by the canonical entities (configs/dnd.yaml)
    MTF          Mordenkainen's Tome of Foes              covered by the canonical entities (configs/dnd.yaml)
    GGR          Guildmasters' Guide to Ravnica           covered by the canonical entities (configs/dnd.yaml)
    ERLW         Eberron: Rising from the Last War        covered by the canonical entities (configs/dnd.yaml)
    RMR          Dungeons & Dragons vs. Rick and Morty: B Rick and Morty: a joke rehash of the basic rules
    EGW          Explorer's Guide to Wildemount           covered by the canonical entities (configs/dnd.yaml)
    ScreenDungeonKit Dungeon Master's Screen: Dungeon Kit     DM screen: rules summaries repeated from the core books
    ScreenWildernessKit Dungeon Master's Screen: Wilderness Kit  DM screen: rules summaries repeated from the core books
    TCE          Tasha's Cauldron of Everything           covered by the canonical entities (configs/dnd.yaml)
    VRGR         Van Richten's Guide to Ravenloft         covered by the canonical entities (configs/dnd.yaml)
    FTD          Fizban's Treasury of Dragons             covered by the canonical entities (configs/dnd.yaml)
    SCC          Strixhaven: A Curriculum of Chaos        covered by the canonical entities (configs/dnd.yaml)
    MPMM         Mordenkainen Presents: Monsters of the M covered by the canonical entities (configs/dnd.yaml)
    ScreenSpelljammer Dungeon Master's Screen: Spelljammer     DM screen: rules summaries repeated from the core books
    BGG          Bigby Presents: Glory of the Giants      covered by the canonical entities (configs/dnd.yaml)
    XPHB         Player's Handbook (2024)                 covered by the canonical entities (configs/dnd.yaml)
    XDMG         Dungeon Master's Guide (2024)            covered by the canonical entities (configs/dnd.yaml)
    XScreen      Dungeon Master's Screen (2024)           DM screen: rules summaries repeated from the core books
    XMM          Monster Manual (2025)                    covered by the canonical entities (configs/dnd.yaml)
    KKW          Krenko's Way                             printed inside GGR, which the canonical entities cover
    EFR          Eberron: Forgotten Relics                printed inside ERLW, which the canonical entities cover
    RMBRE        The Lost Dungeon of Rickedness: Big Rick Rick and Morty adventure
    DD           Wildemount: Dangerous Designs            printed inside EGW, which the canonical entities cover
    FS           Wildemount: Frozen Sick                  printed inside EGW, which the canonical entities cover
    ToR          Wildemount: Tide of Retribution          printed inside EGW, which the canonical entities cover
    US           Wildemount: Unwelcome Spirits            printed inside EGW, which the canonical entities cover
    HoL          Ravenloft: The House of Lament           printed inside VRGR, which the canonical entities cover
    SCC-ARiR     Strixhaven: A Reckoning in Ruins         printed inside SCC, which the canonical entities cover
    SCC-CK       Strixhaven: Campus Kerfuffle             printed inside SCC, which the canonical entities cover
    SCC-HfMT     Strixhaven: Hunt for Mage Tower          printed inside SCC, which the canonical entities cover
    SCC-TMM      Strixhaven: The Magister's Masquerade    printed inside SCC, which the canonical entities cover
```

## 6.3 Spot check and fixes (2026-12-06)

The user reviewed 10 seeded random documents. Fixes:
- `{@dc N}` now prints "DC N". The books never write "DC" before the tag (0 of 8,641 uses).
- Embedded blocks are labelled by kind: "Stat block", "Recipe", "Variant rule", "Spell", …
- 8 more tags rendered (skillCheck, savingThrow, ability, crochet, subclass, creatureFluff,
  coinflip, 5etoolsAudio).
- Recipes, crochet patterns and card decks the books point to now get their full text (D5a):
  231 recipes, 20 crochet patterns and 7 adventure decks. Pointers without a source (all 79 in
  Heroes' Feast) match by name when only one entry has it. Added about 160k tokens.
- Creature stat blocks stay one line; adding adventure-only creatures is on the ROADMAP.

Build after the fixes: no "{@" or "{=" left, no warnings.

```text
dndllm 5etools build → data/dnd_5etools (token counts are estimates: characters / 4)
  documents 19,866, 7.30M tokens: train 18,478, quiz 988 (trained on, no Q&A), val 400 (held out)
  by book kind:
    adventure                    16,469 docs    5.94M
    setting                       1,648 docs  627.05k
    supplement                      981 docs  376.67k
    extra                           768 docs  355.77k
  by setting:
    Forgotten Realms              9,701 docs    3.68M
    Multiverse                    5,426 docs    1.89M
    Greyhawk                      1,064 docs  366.05k
    Ravenloft                       726 docs  230.76k
    Feywild                         424 docs  210.24k
    Planescape                      540 docs  176.73k
    Exandria                        401 docs  170.91k
    Dragonlance                     490 docs  156.76k
    Theros                          242 docs  121.40k
    Spelljammer                     299 docs  110.36k
    Eberron                         146 docs   55.85k
    Stranger Things                 135 docs   42.09k
    Ixalan                           33 docs   18.65k
    Lorwyn                           51 docs   15.80k
    Dominaria                        59 docs   15.23k
    Innistrad                        46 docs   14.12k
    Ravnica                          22 docs    9.39k
    Minecraft                        33 docs    6.91k
    Kaladesh                          9 docs    6.47k
    Amonkhet                          8 docs    5.39k
    Zendikar                          7 docs    2.89k
    Eldraine                          4 docs    2.03k
  by source edition:
    2014                         18,005 docs    6.61M
    2024                          1,861 docs  691.38k
  by source:
    PS-Z         Plane Shift: Zendikar                    setting        7 docs    2.89k | train 7, quiz 0, val 0
    PS-I         Plane Shift: Innistrad                   setting       46 docs   14.12k | train 43, quiz 2, val 1 | empty 3, duplicates 1
    AL           Adventurers League                       extra         12 docs    4.13k | train 11, quiz 1, val 0
    VGM          Volo's Guide to Monsters                 supplement   223 docs  106.40k | train 208, quiz 11, val 4 | empty 11, cut for size 21
    PS-K         Plane Shift: Kaladesh                    setting        9 docs    6.47k | train 9, quiz 0, val 0 | empty 1
    PS-A         Plane Shift: Amonkhet                    setting        8 docs    5.39k | train 8, quiz 0, val 0
    OGA          One Grung Above                          supplement     7 docs    1.49k | train 7, quiz 0, val 0
    PS-X         Plane Shift: Ixalan                      setting       14 docs   11.65k | train 13, quiz 1, val 0 | empty 2
    PS-D         Plane Shift: Dominaria                   setting       59 docs   15.23k | train 55, quiz 3, val 1
    SAC          Sage Advice Compendium (2014)            extra        111 docs   34.60k | train 103, quiz 6, val 2 | cut for size 4
    AI           Acquisitions Incorporated                supplement   189 docs   79.00k | train 176, quiz 9, val 4 | cut for size 10
    AWM          Adventure with Muk                       extra         23 docs    4.40k | train 22, quiz 1, val 0 | empty 1
    MOT          Mythic Odysseys of Theros                setting      218 docs  109.33k | train 203, quiz 11, val 4 | cut for size 4
    HF           Heroes' Feast                            extra        109 docs   79.14k | train 102, quiz 5, val 2 | empty 6
    MGELFT       Muk's Guide to Everything He Learned Fro supplement    16 docs    3.66k | train 15, quiz 1, val 0 | empty 2
    DoD          Domains of Delight                       supplement    38 docs   15.86k | train 35, quiz 2, val 1 | empty 3, cut for size 1
    MaBJoV       Minsc and Boo's Journal of Villainy      supplement   105 docs   32.11k | train 98, quiz 5, val 2 | empty 8
    TD           Tarot Deck                               extra         29 docs    6.25k | train 27, quiz 1, val 1
    AAG          Astral Adventurer's Guide                setting       47 docs   15.93k | train 44, quiz 2, val 1 | empty 1
    BAM          Boo's Astral Menagerie                   setting        9 docs    4.04k | train 9, quiz 0, val 0
    HAT-TG       Thieves' Gallery                         supplement     4 docs      484 | train 4, quiz 0, val 0
    MCV4EC       Monstrous Compendium Volume 4: Eldraine  supplement     4 docs    2.03k | train 4, quiz 0, val 0
    MPP          Morte's Planar Parade                    setting       43 docs   10.91k | train 40, quiz 2, val 1
    SatO         Sigil and the Outlands                   setting      284 docs   75.02k | train 264, quiz 14, val 6 | empty 1, cut for size 23
    AATM         Adventure Atlas: The Mortuary            supplement    25 docs    9.93k | train 24, quiz 1, val 0 | cut for size 1
    HFFotM       Heroes' Feast Flavors of the Multiverse  extra        100 docs   82.98k | train 93, quiz 5, val 2 | empty 12
    BMT          The Book of Many Things                  supplement   331 docs  115.69k | train 307, quiz 17, val 7 | cut for size 8
    DMTCRG       The Deck of Many Things: Card Reference  extra        220 docs   29.64k | train 205, quiz 11, val 4 | empty 68
    PaF          Puncheons and Flagons                    extra         90 docs   46.46k | train 84, quiz 4, val 2 | empty 8
    XSAC         Sage Advice Compendium (2025)            extra         41 docs   16.35k | train 38, quiz 2, val 1 | duplicates 1
    ABH          Astarion's Book of Hungers               supplement    39 docs   10.01k | train 36, quiz 2, val 1 | cut for size 1
    FRAiF        Forgotten Realms: Adventures in Faerûn   setting      428 docs  173.59k | train 398, quiz 21, val 9 | empty 1, cut for size 20
    FRHoF        Forgotten Realms: Heroes of Faerûn       setting      217 docs   93.39k | train 202, quiz 11, val 4 | empty 1, cut for size 11
    NF           Netheril's Fall                          setting       76 docs   23.73k | train 70, quiz 4, val 2 | duplicates 1, cut for size 2
    LFL          Lorwyn: First Light                      setting       51 docs   15.80k | train 47, quiz 3, val 1
    EFA          Eberron: Forge of the Artificer          setting      132 docs   49.58k | train 122, quiz 7, val 3 | empty 1, cut for size 2
    CaBoMP       Crochet: A Book of Many Patterns         extra         33 docs   51.81k | train 30, quiz 2, val 1 | empty 1
    LMoP         Lost Mine of Phandelver                  adventure    284 docs   59.06k | train 264, quiz 14, val 6 | cut for size 1
    HotDQ        Hoard of the Dragon Queen                adventure    322 docs  122.38k | train 300, quiz 16, val 6 | empty 11, cut for size 6
    RoT          Rise of Tiamat                           adventure    230 docs   86.99k | train 213, quiz 12, val 5 | empty 9, duplicates 76, cut for size 12
    PotA         Princes of the Apocalypse                adventure    602 docs  219.03k | train 560, quiz 30, val 12 | cut for size 17
    OotA         Out of the Abyss                         adventure    688 docs  253.79k | train 640, quiz 34, val 14 | cut for size 13
    CoS          Curse of Strahd                          adventure    726 docs  230.76k | train 675, quiz 36, val 15 | empty 6, cut for size 11
    SKT          Storm King's Thunder                     adventure    707 docs  277.37k | train 658, quiz 35, val 14 | empty 3, duplicates 2, cut for size 26
    TftYP-AtG    Tales from the Yawning Portal: Against t adventure    230 docs   59.25k | train 213, quiz 12, val 5 | cut for size 1
    TftYP-DiT    Tales from the Yawning Portal: Dead in T adventure    101 docs   60.52k | train 94, quiz 5, val 2 | duplicates 26, cut for size 10
    TftYP-TFoF   Tales from the Yawning Portal: The Forge adventure     77 docs   31.36k | train 71, quiz 4, val 2 | duplicates 25, cut for size 1
    TftYP-THSoT  Tales from the Yawning Portal: The Hidde adventure     71 docs   39.49k | train 66, quiz 4, val 1 | duplicates 26, cut for size 2
    TftYP-TSC    Tales from the Yawning Portal: The Sunle adventure     77 docs   28.35k | train 71, quiz 4, val 2 | empty 1, duplicates 25, cut for size 1
    TftYP-ToH    Tales from the Yawning Portal: Tomb of H adventure     49 docs   23.61k | train 46, quiz 2, val 1 | duplicates 10
    TftYP-WPM    Tales from the Yawning Portal: White Plu adventure     34 docs   12.87k | train 31, quiz 2, val 1 | duplicates 27
    ToA          Tomb of Annihilation                     adventure    503 docs  240.49k | train 468, quiz 25, val 10 | empty 25, cut for size 28
    TTP          The Tortle Package                       adventure     88 docs   23.02k | train 82, quiz 4, val 2 | empty 1
    TLK          The Lost Kenku                           adventure     20 docs    5.00k | train 19, quiz 1, val 0 | empty 1
    XMtS         X Marks the Spot                         adventure     19 docs    7.00k | train 18, quiz 1, val 0 | empty 1
    WDH          Waterdeep: Dragon Heist                  adventure    637 docs  215.30k | train 592, quiz 32, val 13 | empty 13, cut for size 17
    LLK          Lost Laboratory of Kwalish               adventure     66 docs   44.42k | train 62, quiz 3, val 1 | empty 1, cut for size 1
    WDMM         Waterdeep: Dungeon of the Mad Mage       adventure  1,096 docs  397.08k | train 1,019, quiz 55, val 22 | empty 3, cut for size 23
    AZfyT        A Zib for Your Thoughts                  adventure     22 docs    9.39k | train 21, quiz 1, val 0 | empty 5
    GoS          Ghosts of Saltmarsh                      adventure    639 docs  218.89k | train 594, quiz 32, val 13 | empty 1, duplicates 3, cut for size 33
    HftT         Hunt for the Thessalhydra                adventure     20 docs    6.49k | train 19, quiz 1, val 0
    OoW          The Orrery of the Wanderer               adventure     84 docs  142.64k | train 78, quiz 4, val 2 | duplicates 1
    DIP          Essentials Kit: Dragon of Icespire Peak  adventure    269 docs   63.71k | train 251, quiz 13, val 5 | cut for size 7
    DC           Essentials Kit: Divine Contention        adventure    177 docs   39.82k | train 164, quiz 9, val 4 | cut for size 4
    SDW          Essentials Kit: Sleeping Dragon's Wake   adventure    122 docs   32.12k | train 114, quiz 6, val 2 | duplicates 26, cut for size 4
    SLW          Essentials Kit: Storm Lord's Wrath       adventure    128 docs   38.85k | train 119, quiz 6, val 3 | duplicates 18, cut for size 1
    BGDIA        Baldur's Gate: Descent Into Avernus      adventure    545 docs  218.71k | train 507, quiz 27, val 11 | empty 1, cut for size 19
    LR           Locathah Rising                          adventure     27 docs   14.17k | train 25, quiz 1, val 1
    IMR          Infernal Machine Rebuild                 adventure    180 docs   60.63k | train 167, quiz 9, val 4 | cut for size 2
    MOT-NSS      Theros: No Silent Secret                 adventure     24 docs   12.06k | train 23, quiz 1, val 0 | duplicates 1, cut for size 1
    IDRotF       Icewind Dale: Rime of the Frostmaiden    adventure    758 docs  271.97k | train 705, quiz 38, val 15 | empty 4, duplicates 1, cut for size 56
    CM           Candlekeep Mysteries                     adventure    538 docs  204.24k | train 500, quiz 27, val 11 | empty 1, cut for size 30
    RtG          Return to the Glory                      adventure    106 docs   29.26k | train 99, quiz 5, val 2 | empty 3, duplicates 1, cut for size 6
    AitFR-ISF    Adventures in the Forgotten Realms: In S adventure     42 docs   10.66k | train 39, quiz 2, val 1
    AitFR-THP    Adventures in the Forgotten Realms: The  adventure     40 docs   10.15k | train 37, quiz 2, val 1
    AitFR-AVT    Adventures in the Forgotten Realms: A Ve adventure     30 docs    7.51k | train 27, quiz 2, val 1 | empty 1
    AitFR-DN     Adventures in the Forgotten Realms: Deep adventure     29 docs    8.86k | train 27, quiz 1, val 1 | duplicates 1
    AitFR-FCD    Adventures in the Forgotten Realms: From adventure     30 docs    7.87k | train 27, quiz 2, val 1 | empty 1, duplicates 1
    NRH-ASS      NERDS Restoring Harmony: A Sticky Situat adventure     15 docs    4.10k | train 14, quiz 1, val 0 | empty 1
    NRH-AT       NERDS Restoring Harmony: Adventure Toget adventure     18 docs    5.84k | train 17, quiz 1, val 0 | empty 1, duplicates 2
    NRH-AVitW    NERDS Restoring Harmony: A Voice in the  adventure     22 docs    5.12k | train 21, quiz 1, val 0 | empty 1, duplicates 4
    NRH-AWoL     NERDS Restoring Harmony: A Web of Lies   adventure     10 docs    2.80k | train 10, quiz 0, val 0 | empty 1, duplicates 4
    NRH-CoI      NERDS Restoring Harmony: Circus of Illus adventure     14 docs    4.69k | train 13, quiz 1, val 0 | empty 1, duplicates 5, cut for size 1
    NRH-TCMC     NERDS Restoring Harmony: The Candy Mount adventure     24 docs    5.84k | train 23, quiz 1, val 0 | empty 1, duplicates 5, cut for size 1
    NRH-TLT      NERDS Restoring Harmony: The Lost Tomb   adventure     13 docs    4.18k | train 12, quiz 1, val 0 | empty 1, duplicates 5
    WBtW         The Wild Beyond the Witchlight           adventure    386 docs  194.38k | train 359, quiz 19, val 8 | empty 2, cut for size 28
    CRCotN       Critical Role: Call of the Netherdeep    adventure    401 docs  170.91k | train 373, quiz 20, val 8 | empty 5, duplicates 2, cut for size 29
    JttRC        Journeys through the Radiant Citadel     adventure    547 docs  204.67k | train 509, quiz 27, val 11 | cut for size 13
    DoSI         Dragons of Stormwreck Isle               adventure    111 docs   37.38k | train 103, quiz 6, val 2 | duplicates 1, cut for size 6
    SjA          Spelljammer Academy                      adventure    104 docs   38.41k | train 97, quiz 5, val 2 | empty 7, cut for size 1
    LoX          Light of Xaryxis                         adventure    139 docs   51.99k | train 129, quiz 7, val 3 | empty 4, cut for size 7
    DSotDQ       Dragonlance: Shadow of the Dragon Queen  adventure    490 docs  156.76k | train 456, quiz 24, val 10 | empty 1, duplicates 1, cut for size 22
    KftGV        Keys from the Golden Vault               adventure    555 docs  166.51k | train 516, quiz 28, val 11 | duplicates 2, cut for size 16
    GotSF        Giants of the Star Forge                 adventure     23 docs    8.27k | train 22, quiz 1, val 0 | cut for size 1
    PaBTSO       Phandelver and Below: The Shattered Obel adventure    395 docs  156.76k | train 367, quiz 20, val 8 | empty 1, duplicates 6, cut for size 16
    LK           Lightning Keep                           adventure     33 docs    6.91k | train 30, quiz 2, val 1 | cut for size 1
    ToFW         Turn of Fortune's Wheel                  adventure    188 docs   80.87k | train 175, quiz 9, val 4 | empty 1, cut for size 10
    CoA          Chains of Asmodeus                       adventure    447 docs  158.23k | train 416, quiz 22, val 9 | empty 4, cut for size 23
    PiP          Peril in Pinebrook                       adventure     48 docs   13.87k | train 45, quiz 2, val 1 | empty 3, cut for size 1
    HFStCM       Heroes' Feast: Saving the Children's Men adventure     34 docs   10.56k | train 31, quiz 2, val 1 | cut for size 1
    DitLCoT      Descent into the Lost Caverns of Tsojcan adventure     41 docs   11.95k | train 38, quiz 2, val 1 | duplicates 1, cut for size 1
    LRDT         Red Dragon's Tale: A LEGO Adventure      adventure     55 docs   12.13k | train 51, quiz 3, val 1 | empty 1
    VNotEE       Vecna: Nest of the Eldritch Eye          adventure     27 docs    7.06k | train 25, quiz 1, val 1 | cut for size 1
    VEoR         Vecna: Eve of Ruin                       adventure    529 docs  156.65k | train 492, quiz 26, val 11 | duplicates 5, cut for size 12
    QftIS        Quests from the Infinite Staircase       adventure    519 docs  163.69k | train 483, quiz 26, val 10 | duplicates 10, cut for size 21
    UtHftLH      Uni and the Hunt for the Lost Horn       adventure     24 docs    7.10k | train 23, quiz 1, val 0 | cut for size 1
    ScoEE        Scions of Elemental Evil                 adventure     32 docs   10.49k | train 29, quiz 2, val 1 | duplicates 2, cut for size 1
    HBTD         Hold Back The Dead                       adventure     28 docs    6.19k | train 26, quiz 1, val 1 | empty 1, duplicates 1
    BQGT         Borderlands Quest: Goblin Trouble        adventure     23 docs   11.92k | train 22, quiz 1, val 0 | cut for size 1
    DrDe-ACfaS   Dragon Delves: A Copper for a Song       adventure     51 docs   13.92k | train 47, quiz 3, val 1 | empty 1, cut for size 1
    DrDe-BD      Dragon Delves: Baker's Doesn't           adventure     45 docs   12.00k | train 42, quiz 2, val 1 | empty 1, duplicates 15, cut for size 1
    DrDe-BtS     Dragon Delves: Before the Storm          adventure     33 docs    8.00k | train 30, quiz 2, val 1 | empty 1, duplicates 15, cut for size 1
    DrDe-DaS     Dragon Delves: Death at Sunset           adventure     34 docs    8.56k | train 31, quiz 2, val 1 | empty 1, duplicates 15, cut for size 2
    DrDe-DotSC   Dragon Delves: Dragons of the Sandstone  adventure     32 docs    9.75k | train 29, quiz 2, val 1 | empty 1, duplicates 15, cut for size 1
    DrDe-FWtVC   Dragon Delves: For Whom the Void Calls   adventure     37 docs   10.85k | train 34, quiz 2, val 1 | empty 1, duplicates 16, cut for size 2
    DrDe-SD      Dragon Delves: Shivering Death           adventure     29 docs   10.64k | train 27, quiz 1, val 1 | empty 1, duplicates 15, cut for size 1
    DrDe-TDoN    Dragon Delves: The Dragon of Najkir      adventure     60 docs   13.53k | train 56, quiz 3, val 1 | empty 1, duplicates 15, cut for size 2
    DrDe-TFV     Dragon Delves: The Forbidden Vale        adventure     50 docs   16.83k | train 47, quiz 2, val 1 | empty 1, duplicates 15, cut for size 3
    DrDe-TWoO    Dragon Delves: The Will of Orcus         adventure     27 docs    9.07k | train 25, quiz 1, val 1 | empty 1, duplicates 15
    HotB         Heroes of the Borderlands                adventure    171 docs   53.39k | train 159, quiz 9, val 3 | empty 5, cut for size 2
    WttHC        Stranger Things: Welcome to the Hellfire adventure    115 docs   35.60k | train 107, quiz 6, val 2 | empty 6, duplicates 1, cut for size 4
    FRAiF-TLLoL  The Lost Library of Lethchauntos         adventure     39 docs   13.01k | train 36, quiz 2, val 1 | empty 1, duplicates 2, cut for size 2
    FFotR        Fated Flight of the Recluse              adventure     14 docs    6.27k | train 13, quiz 1, val 0 | cut for size 1
  dropped: empty 282, duplicates 468, cut for size 679
  warnings (documents): none
  skipped sources (36):
    PHB          Player's Handbook (2014)                 covered by the canonical entities (configs/dnd.yaml)
    MM           Monster Manual (2014)                    covered by the canonical entities (configs/dnd.yaml)
    DMG          Dungeon Master's Guide (2014)            covered by the canonical entities (configs/dnd.yaml)
    Screen       Dungeon Master's Screen                  DM screen: rules summaries repeated from the core books
    SCAG         Sword Coast Adventurer's Guide           covered by the canonical entities (configs/dnd.yaml)
    XGE          Xanathar's Guide to Everything           covered by the canonical entities (configs/dnd.yaml)
    MTF          Mordenkainen's Tome of Foes              covered by the canonical entities (configs/dnd.yaml)
    GGR          Guildmasters' Guide to Ravnica           covered by the canonical entities (configs/dnd.yaml)
    ERLW         Eberron: Rising from the Last War        covered by the canonical entities (configs/dnd.yaml)
    RMR          Dungeons & Dragons vs. Rick and Morty: B Rick and Morty: a joke rehash of the basic rules
    EGW          Explorer's Guide to Wildemount           covered by the canonical entities (configs/dnd.yaml)
    ScreenDungeonKit Dungeon Master's Screen: Dungeon Kit     DM screen: rules summaries repeated from the core books
    ScreenWildernessKit Dungeon Master's Screen: Wilderness Kit  DM screen: rules summaries repeated from the core books
    TCE          Tasha's Cauldron of Everything           covered by the canonical entities (configs/dnd.yaml)
    VRGR         Van Richten's Guide to Ravenloft         covered by the canonical entities (configs/dnd.yaml)
    FTD          Fizban's Treasury of Dragons             covered by the canonical entities (configs/dnd.yaml)
    SCC          Strixhaven: A Curriculum of Chaos        covered by the canonical entities (configs/dnd.yaml)
    MPMM         Mordenkainen Presents: Monsters of the M covered by the canonical entities (configs/dnd.yaml)
    ScreenSpelljammer Dungeon Master's Screen: Spelljammer     DM screen: rules summaries repeated from the core books
    BGG          Bigby Presents: Glory of the Giants      covered by the canonical entities (configs/dnd.yaml)
    XPHB         Player's Handbook (2024)                 covered by the canonical entities (configs/dnd.yaml)
    XDMG         Dungeon Master's Guide (2024)            covered by the canonical entities (configs/dnd.yaml)
    XScreen      Dungeon Master's Screen (2024)           DM screen: rules summaries repeated from the core books
    XMM          Monster Manual (2025)                    covered by the canonical entities (configs/dnd.yaml)
    KKW          Krenko's Way                             printed inside GGR, which the canonical entities cover
    EFR          Eberron: Forgotten Relics                printed inside ERLW, which the canonical entities cover
    RMBRE        The Lost Dungeon of Rickedness: Big Rick Rick and Morty adventure
    DD           Wildemount: Dangerous Designs            printed inside EGW, which the canonical entities cover
    FS           Wildemount: Frozen Sick                  printed inside EGW, which the canonical entities cover
    ToR          Wildemount: Tide of Retribution          printed inside EGW, which the canonical entities cover
    US           Wildemount: Unwelcome Spirits            printed inside EGW, which the canonical entities cover
    HoL          Ravenloft: The House of Lament           printed inside VRGR, which the canonical entities cover
    SCC-ARiR     Strixhaven: A Reckoning in Ruins         printed inside SCC, which the canonical entities cover
    SCC-CK       Strixhaven: Campus Kerfuffle             printed inside SCC, which the canonical entities cover
    SCC-HfMT     Strixhaven: Hunt for Mage Tower          printed inside SCC, which the canonical entities cover
    SCC-TMM      Strixhaven: The Magister's Masquerade    printed inside SCC, which the canonical entities cover
```

## Tokens (task 6.4)

`dndllm tokens build --source dnd_5etools` (tokenizer `ca1df91d982467ff`, 4 s on CPU):

| split | files | docs   | tokens    | MB   |
|-------|-------|--------|-----------|------|
| train | 1     | 19,466 | 6,810,549 | 13.6 |
| val   | 1     | 400    | 139,109   | 0.3  |

`train` holds both the train and quiz documents; `val` is the validation file. The 42 token files
of the other sources have the same sha256 before and after. `tokens status`: pending none; total
2,639,215,391 tokens. 5etools adds about 1.6× the D&D canonical token count (4.30M).

## Simplify and code review

Simplify (no behaviour change; a rebuild is byte-identical to the earlier one):
- render.py: tag-free strings skip the regex; nested tags loop on `subn`; type dispatch is a
  class-level table (no per-section dict); `TITLED_TYPES`, `ITEM_TYPES` named once; one
  `_ability_formula` for DC and attack modifier.
- sections.py: a section at the cut level is rendered once (was twice: size check, then flush);
  `_titled` renamed `_starts_section`, as it differs from the renderer's `_titled`.
- blocks.py: dead fallback in `deck_lines` removed; `Refs` name index in one pass.
- Left for a later shared-code change: `header`, `document_id`, the document dict and the report
  helpers are near-copies of the Cosmere ones; `_assert_clean_fail` is copied in four CLI tests.

Code review:
- Fixed: spellcasting `daily` key `"1"` printed "1/day each"; only `"1e"` means each (test added).
  No mapped source has one, so the output did not change.
- As designed (D3): 129 of 19,466 documents (0.7%) are over `max_tokens`, at most 12.6k
  (ToA random encounters): sections with nothing titled inside stay whole.
- Checked against the real data, not a problem: crochet `hooks` are numbers or groups and every
  `size` dimension has `entry`; every index entry has `published`; every recipe amount renders as
  a whole number or a fraction. Hold-out strata are per book (`assign` groups by book first).
- Deliberate: Q&A pairs from the 5etools documents are a follow-up change.

Gates after both: ruff clean, format clean, pytest 667 passed, 3 skipped (GPU).
