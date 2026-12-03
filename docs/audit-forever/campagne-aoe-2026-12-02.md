# Campagne AoE sur les données du 2026-11-30

Branche `claude/campagne-aoe-2ea8e9`, le 2 décembre 2026. But : que les listes de farm en donjon (pack court et route de donjon) mesurent les candidats que les données du 2026-11-30 ont rendus éligibles, et que les deux spés dont le compagnon fixe était un anneau de The Watchers (passé en phase de raid) soient mesurées sur un nouveau compagnon.

Une seule file de calcul, priorité « inférieure à la normale » vérifiée sur Python et sur le simulateur (`Win32_Process.Priority` = 6), `GOMAXPROCS=16` sur 32 cœurs. Une seule suite de tests à la fois. Notes de reprise durables : `_build/dist/aoe-campaign-20261202/progress.md` (dossier ignoré par git).

## Combien de combats

Décision de l'utilisateur, le 2 décembre : 1 500 combats pour le tri large, 2 000 pour la mesure qui décide. Ce que les archives tenaient déjà reste tel quel : 20 000 combats pour le pack court, 1 024 routes pour le donjon (4 096 pour les blocs départagés). La priorité des armes reste à 2 048 combats (son protocole n'a qu'un nombre, verrouillé avec ses sources).

À 2 000 combats, l'erreur d'une mesure du pack court est environ trois fois celle à 20 000 (√10). Côté donjon, 2 000 routes font un peu mieux que les 1 024 d'origine.

### La règle de précision, rendue honnête

Avant cette campagne, la publication refusait toute archive courte qui n'était pas entièrement à 20 000 combats, et le donjon tout bloc qui n'était pas à 1 024 ou 4 096. Plutôt que d'écrire 20 000 sur des mesures à 2 000, chaque mesure porte maintenant son vrai nombre :

- une ligne mesurée par cette campagne porte `iterations: 2000` ; son emplacement porte un enregistrement `extension` (campagne, graine, nombre, la mesure de référence avec laquelle elle est appariée, la liste exacte des lignes) ;
- une spé re-mesurée en entier porte `iterations: 2000` et `campaign: "2026-12-02"` au niveau de la spé ; ses blocs de donjon sont listés dans `extensions[].remeasuredBlocks` de l'archive donjon ;
- `aoe_combined.py` n'accepte que les nombres d'une campagne connue (`CAMPAIGN_ITERATIONS = {"2026-12-02": 2000}`), refuse une ligne qui porte un nombre sans enregistrement d'extension, et normalise chaque ligne par sa propre mesure de référence ;
- l'addon reçoit `shortIterations` / `routeIterations` sur chaque ligne à 2 000, et au niveau de l'emplacement pour une spé re-mesurée.

Aucun fichier verrouillé par hash n'a été modifié : les changements de code sont dans `aoe_combined.py` et `luaout.py` (non verrouillés), et l'outil de campagne est un fichier nouveau, `_build/simulate_aoe_extend.py`. Les tests de `test_aoe_combined.py` couvrent la nouvelle règle (refus de 1 500, d'un nombre sans campagne, d'une ligne sans extension ; normalisation par la référence propre).

## Méthode

L'outil `_build/simulate_aoe_extend.py` réutilise, sans les modifier, les fonctions de la première campagne (`simulate_aoe.compare`, `aoe_weapons._measure_pair`, `simulate_dungeon.block`, `simulate_aoe_weapon_priority.measure_faction`). Trois étapes, chacune reprenable (chaque unité est sauvegardée dès qu'elle finit) :

1. `replay` : rejoue les mesures archivées avec les mêmes graines et les mêmes nombres, et exige des résultats identiques au bit près — chaque bloc de donjon, la référence et la première ligne de chaque emplacement du pack court, et chaque calibration de priorité. L'archive donjon est liée au hash de l'archive courte ; ce lien n'est déplacé que si le rejeu est complet et identique.
2. `measure` : mesure, sur le set de référence archivé, les candidats ajoutés (avec leur propre mesure de référence) et les spés re-mesurées en entier.
3. `apply` : fusionne dans les trois archives, réécrit les profils (seules les lignes changées), recalcule `profileSha256` et `inputsSha256`.

Le tri large (`_build/dist/aoe-campaign-20261202/screen.py`) a mesuré à 1 500 combats, sur le pack court, chaque candidat jamais mesuré. Un candidat passe à la mesure finale si son gain plus deux erreurs standard atteint la 7e ligne archivée de son emplacement (les listes montrent un premier choix et jusqu'à six alternatives), dans au moins une faction. Une arme est jugée dans la paire où elle a été triée (à côté du partenaire de la meilleure paire archivée ; un deux-mains seul).

## Ce qui a été mesuré

| Étape | Contenu | Temps |
| --- | --- | --- |
| Dimensionnement (sans simulation) | candidats éligibles jamais mesurés : 7 620 armures, bijoux et armes à distance, 2 089 armes (deux factions additionnées) | — |
| Tri large, 1 500 combats, pack court | les candidats jamais mesurés, faction par faction | 54 min |
| Rejeu | 42 spé × faction : 1 256 comparaisons, toutes identiques au bit près | 26 min |
| Mesure finale, 2 000 combats, deux scénarios | 487 entrées spé × emplacement (190 objets distincts : 425 entrées d'armure ou de bijou, 62 d'arme), 533 nouvelles paires d'armes avec leurs points de priorité ; Druide Farouche (chat) et Prêtre Ombre re-mesurés en entier | 1 h 30 |

En tout, environ 2 h 50 de simulation, sur une seule file.

Le tri large n'a porté que sur les candidats que les données du 2026-11-30 ont rendus éligibles. Ceux qui l'étaient déjà le 24 novembre (commit 6fa909c) étaient passés par le crible de la première campagne, dont les résultats n'ont pas été archivés. Les re-cribler tous aurait coûté environ 3 h 30 de plus.

### Compagnons fixes déplacés

- **Druide Farouche (chat)** : le second anneau 275981 (The Watchers) est remplacé par 22255 Magma Forged Band.
- **Prêtre Ombre** : 275973 (The Watchers) est remplacé par 22433 Don Mauricio's Band.

Le compagnon fait partie du set de référence porté dans chaque comparaison (un seul `inputsSha256` par spé). Ces deux spés sont donc re-mesurées en entier, sur tous les emplacements, dans les deux scénarios et pour les deux factions, à 2 000 combats et 2 000 routes. Ce sont les 60 blocs de `remeasuredBlocks`. Le nouveau compagnon est retiré de la liste des candidats de son emplacement, comme le voulait la première campagne.

### Écartés, et pourquoi

- **72 pièces Artisan's Tier** : elles ne sont plus pré-raid depuis la fusion de `foreverdb-update` (caeb9f2), selon la décision de l'utilisateur du 2 décembre. 46 d'entre elles étaient dans le dimensionnement et ont été criblées à 1 500 combats, sur le pack court seulement, avant cette fusion. Aucune n'a été mesurée à 2 000 ni ajoutée à une liste. Aucune n'était dans un profil ni dans une archive.
- **3 armes d'une seule faction** :
  - 281586 Elderwild Construction Hammer (Horde) ;
  - 270112 Gryphon Rider's Crop (Alliance) ;
  - 276334 Hand-Hewn Buckler (Horde).

  Un profil tient une seule liste pour les deux factions, et la première campagne refusait déjà ces pièces (`validate_availability`).
- **2 boucliers** : 22336 et 275649. Le client et le simulateur ne donnent pas la même valeur de blocage, et la première campagne refuse ce cas (`aoe_weapons._check_weapon_damage`).

### Pièces archivées que les nouvelles données ne comptent plus en pré-raid

Les anneaux de The Watchers sont dans la liste des candidats aux doigts de la plupart des spés. On trouve aussi 22225 (tête, Mages et Prêtres) et 23237 (doigt, Démonistes et Mage Feu). Ces lignes gardent la mesure de la première campagne. Les listes les montrent à partir de la phase que les données leur donnent. La campagne n'applique les contrôles de vivier pré-raid qu'aux candidats ajoutés. Une spé re-mesurée en entier est contrôlée en entier.

### Références à faire trancher

Deux sets de référence portent des pièces que le jeu a ajoutées sans source connue (groupe `u`, phase 9) :
- les épaules 226936 Sorcerer's Mantle des trois Mages ;
- les épaules 227003 Pauldrons of The Five Thunders du Chaman Élémentaire.

Elles ne sont ni confirmées pré-raid ni rattachées à un raid. Le plan les accepte comme références archivées (`acceptedReferences`), et ces spés n'ont pas été re-mesurées. Si l'utilisateur les retire, il faudra re-mesurer ces quatre spés en entier, à environ 10 min chacune.

### Lord Sakrasis' Scepter (5028) re-mesuré sans son effet

5028 est une main gauche dont la seule stat du jeu est +6 Intelligence. Dans le checkout WoWSims 07648faf, `sim/common/forever/stat_bonus_procs_auto_gen.go` lui donne un sort de 56 points de dégâts Sacré à chaque sort lancé (« every time, CallbackOnCastComplete »). `tools/database/overrides/weapon_procs.go` la range sous « TODO: waiting for PPM data ». Le simulateur déclenchait donc l'effet à chaque incantation, d'où des gains de +175 à +600 sur le pack court. La re-mesure en cible unique l'écarte déjà (`EASYBIS_DROP_EFFECTS=5028`, qui le retire de la table `itemEffects`). La revue d'avant publication l'a relevé ici aussi.

Re-mesure, le 2 décembre (`simulate_aoe_extend.py item-measure` / `item-apply`, 15 min de simulation) :

- WoWSims est construit sans l'effet par l'overlay Go : `applyItemEffects` ne l'applique pas, et `HasItemEffect` ne le signale pas.
- Aucun set de référence ne porte 5028 : ni les armes de référence, ni les compagnons, ni les objets de comparaison, ni la tenue de référence des 21 spés. Aucune spé n'est donc à refaire en entier.
- Les 140 paires d'armes qui contiennent 5028 (10 spés, deux factions) sont re-mesurées dans les deux scénarios, avec leurs points de priorité. Toutes venaient de cette campagne, à 2 000 combats et 2 000 routes. Chacune garde son nombre et la mesure de référence à laquelle elle est appariée.
- Vérifications, toutes identiques au bit près :
  - chaque mesure de référence ;
  - la calibration de la priorité ;
  - une paire témoin par arme tenue avec 5028 (sa meilleure autre paire, à son propre nombre de combats, souvent 20 000 combats et 1 024 ou 4 096 routes). Ce sont 140 paires.
- Sans l'effet, les paires avec 5028 vont de −718 à +78 points de dégâts par pack contre les armes de référence, sur le pack court. Avec l'effet, elles montaient jusqu'à +603. 5028 sort des sept premières places de toutes les listes de hors-main.
- Les lignes des mains sont recalculées pour les armes tenues avec 5028. Une arme dont la meilleure paire change reprend sa meilleure autre paire, celle dont la paire témoin a donné les détails.
- `aoe_combined.validate_dropped_effects` refuse désormais toute archive dont une paire avec 5028 n'est pas dans la liste re-mesurée sans l'effet (`extensions[].droppedEffects` / `remeasuredPairs`).

Au passage, `aoe_combined` prend maintenant, pour une ligne d'extension de Helm of Fire, la durée de route de sa propre mesure de référence et non celle de l'emplacement. L'écart était de 0,00008 point pour la Fureur et la Vindicte.

### Pièces à Malleable Essence of Nature, passées en phase de raid le 3 décembre

D'après la description donnée par l'utilisateur, Malleable Essence of Nature (274030) s'obtient en désenchantant du butin de Hyjal Summit et de Barrow Deeps. Les 25 pièces qui en demandent passent donc en phase 1 (`phases.RAID_CRAFTS`, commit 942ad75). Les 15 que la campagne avait mesurées gardent leur mesure, mais ne sont plus montrées (`aoe_combined.ARCHIVED_ONLY_ITEMS`).

Trois d'entre elles sont des armes : 279259 Ironwood Blade, 279260 Forest Defender's Axe et 279261 Greenhammer. Jusqu'ici, la liste AoE classait chaque arme sur sa meilleure paire mesurée, puis la publication sautait la ligne si la partenaire n'était plus disponible. Des armes encore disponibles disparaissaient ainsi avec leur partenaire : 37 lignes en tout, dont toute la main gauche AoE du Druide Farouche (chat) dans les deux factions.

Désormais, `aoe_combined._weapon_items` ne classe que les paires dont les deux armes sont disponibles pour la faction (`available`, fourni par `luaout`). Une arme se replie donc sur sa meilleure paire avec une partenaire encore disponible, dans les deux scénarios et pour la priorité des armes. Les rangs sont recalculés sur les paires restantes. Le même repli couvre les armes qu'une seule faction peut avoir.

La publication vérifie maintenant que chaque arme qu'une faction peut tenir a sa ligne. Elle refuse une arme disponible qui n'aurait aucune paire mesurée avec une partenaire disponible. Il n'y en a aucune : rien n'a été mesuré pour ce changement.

Comparé à la version publiée 1.11.0 (314a0bc), `Data/Aoe.lua` passe de 6 834 à 6 718 lignes. Ce sont exactement les 116 lignes des 15 pièces. Aucune liste n'est vide, et aucune ne perd une autre pièce.

Contrôles faits pour ce changement :
- Aucune arme de référence, aucun compagnon fixe et aucun objet de comparaison n'est une des 15 pièces.
- La tenue de référence du Prêtre Ombre portait en revanche au dos 279269 (Fel Cape), venue du preset WoWSims `testing.build.json`, et elle servait dans toutes les comparaisons de cette spé. L'utilisateur a demandé de la remplacer le 3 décembre.
  - La cape de référence est maintenant 272411 Arcanoweave Cloak (`referenceItems.back`). C'est la règle suivie pour les anneaux de The Watchers : la meilleure cape que l'archive classe pour la spé dans les deux factions, une fois 279269 écartée. Elle mène nettement : 1,24 contre 1,08 pour l'Alliance, 1,16 contre 1,03 pour la Horde, avec une erreur de ±0,02.
  - 279269 quitte les candidates de la spé.
  - La spé est re-mesurée en entier, à 2 000 combats et 2 000 routes, dans les deux factions, avec les points de priorité des armes. L'effet de 5028 reste retiré.
  - L'apply s'appuie sur le rejeu complet du 2 décembre (même checkout, même outil de mesure).
  - Un bloc re-mesuré une seconde fois prend le dernier nombre de combats (`extensions[].remeasuredBlocks`). Le garde-fou de 5028 reconnaît une spé re-mesurée en entier sans l'effet.
  - Résultat : aucun des 30 premiers choix de la spé ne change, ni les trois premières places de chaque liste. Seules des places plus basses s'échangent (à partir de la 4e pour les mains de la Horde, de la 5e pour la main droite et la taille de la Horde). Aucune autre spé ne bouge.
- `secondarySchoolItems` des trois Démonistes cite 279269. Cela permet seulement de compter les dégâts de son école secondaire quand on juge si la cape est une candidate AoE. La cape restant mesurée et non montrée, cela n'a aucun autre effet. Si elle quittait un jour les candidats du profil, elle devrait aussi quitter cette liste (`validate_profile_selection`).

## Ce qui change dans les listes

Les nouvelles lignes donnent 73 premiers choix (spé × faction × emplacement) parmi les spés étendues, et 611 lignes dans les sept premières places des listes. Les premiers choix qui changent, en vue par défaut :

- **Hors-main des lanceurs de sorts** : aucun changement. Mesuré avec l'effet que le simulateur lui prête, 5028 Lord Sakrasis' Scepter passait premier dans 16 listes ; re-mesuré sans cet effet (voir plus bas), il sort des sept premières places partout, et 18316 ou 22329 restent premiers. En main droite du Givre, 944 reste premier (22383 ne passait devant qu'en paire avec 5028).
- **Têtes** : 19998 Bloodvine Lens (Équilibre), 226976 (Vindicte), 226957 (Ombre, re-mesure), 227021 (Élémentaire, Amélioration), 226792 (Farouche chat, re-mesure).
- **Anneaux** : 260219 premier pour la Vindicte, l'Amélioration, les Guerriers Armes et Fureur ; 284282 pour le Farouche (chat, re-mesure).
- **Mains** : 867 Gloves of Holy Might devient premier pour la Vindicte, Armes et (Horde) le Farouche, mais avec une grande erreur (±0,3 à ±0,6) — voir plus bas.
- **Jambes des Démonistes** : 286640 devant 286986 / 13170.
- **Armes à distance** : 275837 pour Givre et Affliction ; 280083 pour Armes.
- **Autres** : dos 14134 (Élémentaire), 13340 (Farouche, re-mesure) ; torse 227024 (Amélioration) ; poignets 20481 (Vindicte) ; cou 14558 (Shockadin) ; épaules 275737 (Fureur) ; mains 18238 (Équilibre, Horde), 22194 (Précision, Horde) ; hors-main 18484 pour les Chasseurs Maîtrise des bêtes et Survie (priorité des armes).

La liste complète est dans `_build/dist/aoe-campaign-20261202/picks-diff.txt` (non suivi par git), produite par `picks.py`.

## Premiers choix trop proches pour être sûrs

Un premier choix est « proche » quand l'écart avec le second est inférieur à deux erreurs standard de cet écart. Après la campagne, il y en a 158. Environ 110 d'entre eux étaient déjà dans l'archive à 20 000 combats. Les 48 qui touchent une ligne à 2 000 combats ou une spé re-mesurée :

- **Mains, Gloves of Holy Might (867) contre la tête de liste** : Farouche (chat), Vindicte, Finesse, Amélioration, Armes, Fureur. L'effet de l'objet est aléatoire, d'où une erreur de ±0,25 à ±0,6 point. L'ordre entre 867 et 19049 / 15063 / 17007 / 227022 n'est pas sûr, et il diffère même d'une faction à l'autre pour le Farouche.
- **Farouche (chat), re-mesuré** : pieds 12553 / 252468, doigt 284282 / 2246, taille 272396 / 19044, poignets 18375 / 270124.
- **Poignets des Chasseurs** : 18375 / 270125.
- **Ombre, re-mesuré** : cou 19426 / 23125 (écart nul), poignets 254067 / 18497.
- **Anneaux** : 260219 / 13098 (Amélioration, Fureur), 260219 / 284282 (Armes), 22433 / 22326 (Destruction).
- **Divers** : épaules 275737 / 12927 (Fureur) ; dos 14134 / 272411 (Élémentaire), 13340 / 22337 (Armes) ; tête 226976 / 250599 (Vindicte) ; poignets 20481 / 279256 (Vindicte) ; pieds 252578 / 252601 (Amélioration), 226857 / 287033 (Fureur, Horde) ; jambes 286640 / 14577 (Destruction) ; mains 18238 / 17721 (Équilibre, Horde), 22194 / 18368 (Précision, Horde).

Ces ordres sont gardés tels que mesurés. Aucun n'est réordonné à la main. Dans la plupart de ces cas, l'erreur vient surtout de la route de donjon, pas du pack court. Passer le pack court seul à 20 000 combats ne les départagerait donc pas. Il faudrait aussi mesurer les routes à 20 000, pour environ 20 minutes de simulation (`tiebreak-plan.json` dans le dossier de campagne, 146 lignes ; pas lancé).

## Vérifications

- Rejeu : 1 256 comparaisons archivées, toutes identiques. L'archive donjon le note (`extensions[].replayedIdentical`) et ne se relie à la nouvelle archive courte qu'après ce rejeu (`shortArchiveSha256Before`).
- `python -I _build/build.py` passe. `Data/Aoe.lua` est reconstruit, et `Items.lua` et `Reputation.lua` gagnent les entrées des pièces nouvellement listées. `notes.json` est accepté par le build ; sa seule note AoE (33 PA contre les humanoïdes) reste vraie.
- Suites de tests : les 43 suites ont été lancées une à une avec `python -P`. 40 passent après le réalignement ci-dessous, et 3 échouent à cause de la fusion.
  - **Réaligné par la campagne** : `test_aoe.py`, ordre des casques du Farouche (chat). Avec la re-mesure, 226792 passe en tête (3,79 et 4,05 contre environ 3,0). Blue Suede Hat reste troisième, comme le veut la règle de `aoe_combined`. La suite passe après réalignement.
  - **Non réalignées ici** : `test_comparisons.py` (épaules Destruction, −19 au lieu de −33), `test_generator.py` (deux tests de sources QuestieDB : pièces de raid désormais sourcées, groupe `q`) et `test_hunter_bm.py` (mains pré-raid, 273901 Artisan's Tier n'y est plus). Ces trois suites échouent déjà sur le commit de fusion de `foreverdb-update` (225b238), sans rien de cette campagne. Leur réalignement revient à cette branche, que la session d'origine a dit qu'elle réalignerait.

## Pour refaire

```
run.cmd _build/dist/aoe-campaign-20261202/screen.py --sizing sizing-delta.json   (tri large, reprenable)
python -I _build/dist/aoe-campaign-20261202/select.py > plan-report.txt           (plan.json)
run.cmd _build/dist/aoe-campaign-20261202/check_plan.py                           (contrôles, sans simulation)
run.cmd _build/dist/aoe-campaign-20261202/extend.py replay | measure | apply
```

`extend.py` appelle `_build/simulate_aoe_extend.py` avec le Go hors ligne, le checkout WoWSims 07648faf (hors de `AppData\Local`, que l'application virtualise) et le dossier de travail `C:\Users\schmi\easybis-aoe-20261202\extend`.
