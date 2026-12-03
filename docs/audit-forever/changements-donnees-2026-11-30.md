# Ce que change le passage aux données ForeverDB du 30 novembre 2026

Relevé du 30 novembre 2026, branche `claude/tests-verts-dfb974` comparée à `main` (Easy BIS 1.10.12). La comparaison reprend ce qu'un joueur voit avec les réglages par défaut : phase pré-raid, objets sans source masqués, sans plafond de rang, récompenses JcJ absentes des listes JcE et présentes dans les listes JcJ. Elle passe par `ladders.visible_slots`, `weapon_lists` et `picks` pour chaque classe, spécialisation, liste, emplacement et faction, soit 1800 cases.

**279 premiers choix changent sur 1800**, dont 34 en JcE et 245 en JcJ. Avant les corrections décrites plus bas, la branche en changeait 334. Les scores sont ceux du générateur. Les objets sont donnés sous leur nom anglais, l'identifiant et le score entre parenthèses.

## Bilan par cause

| Cause | Cases | Avis |
| --- | ---: | --- |
| Un rang d'honneur donné aux pièces Premier par ForeverDB | 223 | Attendu |
| Pièces de palier redevenues fabricables (Artisan's Tier) | 18 | **À trancher** |
| Counterattack Lodestone ajouté aux bijoux | 14 | Attendu |
| Sceaux d'Eldre'Thalas affichés avec leur puissance | 8 | Attendu |
| Ensembles 0,5 lus dans le jeu, vendeur connu | 8 | Attendu |
| Source nouvelle de QuestieDB | 3 | À vérifier en jeu |
| Pièces partagées entre classes ou appariées entre factions | 5 | Attendu |
| Poids du Chasseur | 0 | Régression corrigée |
| Pièce sortie des listes de ForeverDB ou réservée à une classe, seule cause | 0 | Chaque ancienne pièce est remplacée par une mieux notée |

Aucun premier choix n'a quitté les listes sans remplaçant. Le premier choix d'avant reste visible partout dans les alternatives. Le score total des premiers choix ne baisse que dans deux cases, les bijoux du Chasseur de la Horde (voir « Partage et appariement »).

## Premiers choix changés

### Pièces Premier : 223 cases, toutes en JcJ

Dans `main`, ces pièces n'avaient pas de source et restaient masquées hors de l'option « Disponible maintenant ». ForeverDB donne maintenant un rang à 318 pièces Premier sur 528 (indice de type « piste », pas une observation de vendeur). 104 restent sans source. Le classement suit les statistiques, donc les pièces passent devant les anciennes pièces Field Marshal, Warlord, Highlander ou Defiler. Les rangs vont de 8 à 13. Les prix et les rangs de `ranks.py`, lus en jeu sur la version 1.60.1.71139, ne changent pas. Avec « Disponible maintenant », le plafond de la semaine s'applique comme avant.

| Spécialisation | Faction | Emplacements et nouveau premier choix |
| --- | --- | --- |
| Druide Balance | A | Tête 273394 (était 16451) ; Épaules 273392 (était 20061) ; Torse 273395 (était 16452) ; Mains 273391 (était 226777) ; Jambes 273393 (était 22752) ; Pieds 273396 (était 226774) |
| Druide Balance | H | Tête 273406 (était 16550) ; Épaules 273407 (était 20176) ; Torse 273405 (était 16549) ; Mains 273411 (était 226777) ; Jambes 273408 (était 22747) ; Pieds 273410 (était 226774) |
| Druide Feral (Bear) | A | Tête 272760 (était 279253) ; Poignets 272754 (était 19587) ; Mains 272757 (était 16448) ; Taille 272756 (était 272396) ; Pieds 272768 (était 20052) |
| Druide Feral (Bear) | H | Tête 272515 (était 279253) ; Poignets 272518 (était 19587) ; Mains 272520 (était 16555) ; Taille 272521 (était 272396) ; Pieds 272519 (était 20186) |
| Druide Restoration | A | Épaules 273400 (était 14139) ; Torse 273403 (était 10020) ; Poignets 273397 (était 18525) ; Mains 273399 (était 271945) ; Jambes 273401 (était 279254) ; Pieds 273404 (était 275609) |
| Druide Restoration | H | Épaules 273415 (était 14139) ; Torse 273413 (était 10020) ; Poignets 273417 (était 18525) ; Mains 273419 (était 272097) ; Jambes 273416 (était 279254) ; Pieds 273418 (était 275609) |
| Druide Feral (Cat) | A | Tête 272760 (était 279253) ; Poignets 272754 (était 19587) ; Mains 272757 (était 16448) ; Taille 272756 (était 272396) ; Pieds 272768 (était 20052) |
| Druide Feral (Cat) | H | Tête 272515 (était 279253) ; Poignets 272518 (était 19587) ; Mains 272520 (était 16555) ; Taille 272521 (était 272396) ; Pieds 272519 (était 20186) |
| Chasseur Beast Mastery | A | Taille 272773 (était 16464) |
| Chasseur Beast Mastery | H | Taille 272537 (était 16572) |
| Chasseur Marksmanship | A | Taille 272773 (était 22207) |
| Chasseur Marksmanship | H | Taille 272537 (était 22207) |
| Chasseur Survival (Melee) | A | Taille 272773 (était 20043) |
| Chasseur Survival (Melee) | H | Taille 272537 (était 20150) |
| Chasseur Survival (Ranged) | A | Taille 272773 (était 22207) |
| Chasseur Survival (Ranged) | H | Taille 272537 (était 22207) |
| Mage Arcane | A | Poignets 272747 (était 19595) |
| Mage Arcane | H | Poignets 272503 (était 19595) |
| Mage Fire | A | Poignets 272747 (était 19595) |
| Mage Fire | H | Poignets 272503 (était 19595) |
| Mage Frost | A | Poignets 272747 (était 19595) |
| Mage Frost | H | Poignets 272503 (était 19595) |
| Paladin Holy | A | Tête 273332 (était 252561) ; Épaules 273334 (était 271957) ; Torse 273331 (était 16473) ; Poignets 273327 (était 13969) ; Mains 273329 (était 271945) ; Jambes 273333 (était 250600) ; Pieds 273330 (était 16472) |
| Paladin Holy | H | Tête 274253 (était 252561) ; Épaules 274255 (était 272107) ; Torse 274252 (était 280013) ; Poignets 274248 (était 13969) ; Mains 274250 (était 272097) ; Jambes 274254 (était 250600) ; Pieds 274251 (était 275621) |
| Paladin Protection | A | Tête 272783 (était 16474) ; Épaules 272785 (était 16476) ; Poignets 272778 (était 16469) ; Mains 272780 (était 16471) ; Taille 272779 (était 272405) ; Jambes 272784 (était 16475) ; Pieds 272781 (était 16472) |
| Paladin Protection | H | Tête 274239 (était 22411) ; Épaules 274241 (était 272108) ; Torse 274238 (était 12895) ; Poignets 274234 (était 19578) ; Mains 274236 (était 279264) ; Taille 274235 (était 272405) ; Jambes 274240 (était 22651) ; Pieds 274237 (était 279263) |
| Paladin Retribution | A | Tête 272783 (était 12640) ; Torse 272782 (était 16473) ; Taille 272779 (était 13142) ; Pieds 272781 (était 16472) |
| Paladin Retribution | H | Tête 274239 (était 12640) ; Torse 274238 (était 11726) ; Mains 274236 (était 272095) ; Taille 274235 (était 13142) ; Pieds 274237 (était 279263) |
| Paladin Shockadin | A | Épaules 272785 (était 16476) ; Poignets 273327 (était 16469) ; Mains 272780 (était 16471) ; Taille 273328 (était 272405) ; Pieds 272781 (était 16472) |
| Paladin Shockadin | H | Tête 274239 (était 250599) ; Épaules 274241 (était 272107) ; Torse 274238 (était 18312) ; Poignets 274248 (était 226985) ; Mains 274236 (était 272101) ; Taille 274249 (était 272405) ; Jambes 274240 (était 22651) ; Pieds 274237 (était 279263) |
| Prêtre Discipline | A | Épaules 273423 (était 17604) ; Poignets 273425 (était 19595) ; Mains 273427 (était 20717) ; Taille 273428 (était 254081) ; Jambes 273422 (était 17603) ; Pieds 273426 (était 17607) |
| Prêtre Discipline | H | Épaules 273433 (était 17622) ; Poignets 273430 (était 19595) ; Mains 273431 (était 20717) ; Taille 273432 (était 254081) ; Jambes 273436 (était 17625) ; Pieds 273429 (était 17618) |
| Prêtre Holy | A | Épaules 273423 (était 17604) ; Poignets 273425 (était 19595) ; Mains 273427 (était 20717) ; Taille 273428 (était 254081) ; Jambes 273422 (était 17603) ; Pieds 273426 (était 17607) |
| Prêtre Holy | H | Épaules 273433 (était 17622) ; Poignets 273430 (était 19595) ; Mains 273431 (était 20717) ; Taille 273432 (était 254081) ; Jambes 273436 (était 17625) ; Pieds 273429 (était 17618) |
| Prêtre Shadow | A | Poignets 272822 (était 19595) ; Mains 272824 (était 17608) ; Pieds 272823 (était 17607) |
| Prêtre Shadow | H | Poignets 272571 (était 19595) ; Mains 272572 (était 17620) ; Pieds 272570 (était 17618) |
| Voleur Assassination | A | Pieds 272755 (était 16446) |
| Voleur Assassination | H | Pieds 272523 (était 16558) |
| Voleur Combat | A | Pieds 272755 (était 16446) |
| Voleur Combat | H | Pieds 272523 (était 16558) |
| Voleur Subtlety | A | Mains 272763 (était 16454) ; Pieds 272755 (était 16446) |
| Voleur Subtlety | H | Mains 272525 (était 16560) ; Pieds 272523 (était 16558) |
| Chaman Elemental | A | Tête 274203 (était 274178) ; Épaules 274205 (était 20061) ; Torse 274202 (était 274179) ; Poignets 274201 (était 19595) ; Mains 274199 (était 274193) ; Taille 274200 (était 18405) ; Jambes 274204 (était 22752) ; Pieds 274198 (était 227007) |
| Chaman Elemental | H | Tête 273341 (était 16578) ; Épaules 273343 (était 23260) ; Torse 273340 (était 16577) ; Poignets 273339 (était 19595) ; Mains 273337 (était 22867) ; Taille 273338 (était 18405) ; Jambes 273342 (était 16579) ; Pieds 273336 (était 16573) |
| Chaman Enhancement | A | Tête 274188 (était 279253) ; Épaules 274190 (était 20059) ; Torse 274187 (était 11726) ; Poignets 274186 (était 279256) ; Mains 274184 (était 271948) ; Taille 274185 (était 20043) ; Pieds 274183 (était 14616) |
| Chaman Enhancement | H | Tête 272543 (était 16578) ; Torse 272542 (était 11726) ; Poignets 272541 (était 279256) ; Taille 272540 (était 20150) ; Pieds 272538 (était 14616) |
| Chaman Restoration | A | Tête 274211 (était 252561) ; Épaules 274213 (était 279255) ; Torse 274210 (était 280013) ; Poignets 274209 (était 13969) ; Mains 274207 (était 271945) ; Jambes 274212 (était 12945) ; Pieds 274206 (était 275621) |
| Chaman Restoration | H | Tête 273349 (était 252561) ; Épaules 273351 (était 279255) ; Torse 273348 (était 280013) ; Poignets 273347 (était 13969) ; Mains 273345 (était 272097) ; Jambes 273350 (était 12945) ; Pieds 273344 (était 16573) |
| Démoniste Affliction | A | Poignets 272806 (était 19595) ; Mains 272808 (était 17584) ; Taille 272809 (était 18405) ; Pieds 272807 (était 17583) |
| Démoniste Affliction | H | Poignets 272555 (était 19595) ; Mains 272556 (était 17588) ; Taille 272557 (était 18405) ; Pieds 272554 (était 17586) |
| Démoniste Demonology | A | Poignets 272806 (était 19595) ; Mains 272808 (était 17584) ; Taille 272809 (était 18405) ; Pieds 272807 (était 17583) |
| Démoniste Demonology | H | Poignets 272555 (était 19595) ; Mains 272556 (était 17588) ; Taille 272557 (était 18405) ; Pieds 272554 (était 17586) |
| Démoniste Destruction | A | Poignets 272806 (était 19595) ; Mains 272808 (était 17584) ; Taille 272809 (était 18405) ; Pieds 272807 (était 17583) |
| Démoniste Destruction | H | Poignets 272555 (était 19595) ; Mains 272556 (était 17588) ; Taille 272557 (était 18405) ; Pieds 272554 (était 17586) |
| Guerrier Arms | A | Torse 272786 (était 16477) ; Taille 272791 (était 16482) |
| Guerrier Arms | H | Torse 272506 (était 16541) ; Taille 272512 (était 16547) |
| Guerrier Fury | A | Taille 272791 (était 16482) |
| Guerrier Fury | H | Taille 272512 (était 16547) |
| Guerrier Protection | A | Mains 272793 (était 16484) ; Taille 272791 (était 16482) |
| Guerrier Protection | H | Mains 272513 (était 16548) ; Taille 272512 (était 16547) |

### Artisan's Tier : 18 cases en JcE

| Spécialisation | Liste | Emplacement | Faction | Avant | Maintenant |
| --- | --- | --- | --- | --- | --- |
| Druide Restoration | JcE | Épaules | les deux | Mooncloth Shoulders (14139, 43,4) | Grovekeeper Pauldrons (273894, 44,1) |
| Druide Feral (Cat) | JcE | Pieds | les deux | Swiftwalker Boots (12553, 16,7) | Grovekeeper Sandals (273891, 18,3) |
| Chasseur Survival (Ranged) | JcE | Jambes | les deux | Plaguehound Leggings (18736, 42,6) | Wildstalker's Legguards (273900, 43,7) |
| Paladin Protection | JcE | Épaules | les deux | Soulforge Pauldrons (226987, 87,7) | Justice Pauldrons (273918, 93,3) |
| Prêtre Discipline | JcE | Épaules | les deux | Mooncloth Shoulders (14139, 42,9) | Pauldrons of Conviction (273926, 46,0) |
| Prêtre Holy | JcE | Épaules | les deux | Mooncloth Shoulders (14139, 44,0) | Pauldrons of Conviction (273926, 46,1) |
| Guerrier Protection | JcE | Épaules | A | Theramore Spaulders (271959, 87,1) | Pauldrons of Glory (273950, 95,2) |
| Guerrier Protection | JcE | Jambes | les deux | Legguards of Heroism (226868, 113,6) | Legguards of Glory (273948, 115,9) |
| Guerrier Protection | JcE | Pieds | les deux | Sabatons of Heroism (226871, 87,9) | Sabatons of Glory (273951, 89,8) |
| Guerrier Protection | JcE | Épaules | H | Darkspear Spaulders (272108, 87,1) | Pauldrons of Glory (273950, 95,2) |

Les patrons sont vendus par Aisarra Nightmeadow (PNJ 264797, mont Hyjal). Le réactif *Malleable Essence of Nature* (274030) n'a de source ni dans la capture, ni dans ForeverDB, ni dans QuestieDB. Le texte du jeu porte « Unique-Equipped: Artisan's Tier (1) ». **Un joueur ne peut donc en porter qu'une**, alors que la liste Guerrier Protection en propose trois à la fois (jambes, épaules, pieds). Le générateur n'applique une limite d'équipement qu'à l'intérieur des anneaux et des bijoux. Environ 103 pièces portent cette limite (273884 à 273951 et 276538 à 276541). Deux décisions appartiennent à l'utilisateur : garder ces pièces en pré-raid sans source pour le réactif, et appliquer ou non la limite entre emplacements.

### Counterattack Lodestone : 14 cases en JcJ

| Spécialisation | Liste | Emplacement | Faction | Avant | Maintenant |
| --- | --- | --- | --- | --- | --- |
| Druide Feral (Bear) | JcJ | Bijoux | A | Talisman of Arathor (20071, 13,2) | Counterattack Lodestone (18537, 15,0) |
| Druide Feral (Bear) | JcJ | Bijoux | H | Defiler's Talisman (20072, 13,2) | Counterattack Lodestone (18537, 15,0) |
| Druide Feral (Cat) | JcJ | Bijoux | A | Talisman of Arathor (20071, 13,2) | Counterattack Lodestone (18537, 15,0) |
| Druide Feral (Cat) | JcJ | Bijoux | H | Defiler's Talisman (20072, 13,2) | Counterattack Lodestone (18537, 15,0) |
| Chasseur Beast Mastery | JcJ | Bijoux | A | Cleansed Vilebranch Medallion (270275, 13,3) | Counterattack Lodestone (18537, 13,5) |
| Chasseur Beast Mastery | JcJ | Bijoux | H | Rune of the Guard Captain (19120, 13,3) | Counterattack Lodestone (18537, 13,5) |
| Chasseur Survival (Melee) | JcJ | Bijoux | A | Cleansed Vilebranch Medallion (270275, 16,1) | Counterattack Lodestone (18537, 18,0) |
| Chasseur Survival (Melee) | JcJ | Bijoux | H | Rune of the Guard Captain (19120, 16,1) | Counterattack Lodestone (18537, 18,0) |
| Voleur Subtlety | JcJ | Bijoux | A | Cleansed Vilebranch Medallion (270275, 14,0) | Counterattack Lodestone (18537, 15,0) |
| Voleur Subtlety | JcJ | Bijoux | H | Rune of the Guard Captain (19120, 14,0) | Counterattack Lodestone (18537, 15,0) |
| Chaman Enhancement | JcJ | Bijoux | A | Cleansed Vilebranch Medallion (270275, 14,7) | Counterattack Lodestone (18537, 15,0) |
| Chaman Enhancement | JcJ | Bijoux | H | Rune of the Guard Captain (19120, 14,7) | Counterattack Lodestone (18537, 15,0) |
| Guerrier Arms | JcJ | Bijoux | A | Cleansed Vilebranch Medallion (270275, 14,7) | Counterattack Lodestone (18537, 15,0) |
| Guerrier Arms | JcJ | Bijoux | H | Rune of the Guard Captain (19120, 14,7) | Counterattack Lodestone (18537, 15,0) |

18537 vient du tribut de Hache-Tripes nord (Gordok Tribute, 24,75 %). ForeverDB l'a remis dans les listes, où il manquait.

### Sceaux royaux d'Eldre'Thalas : 8 cases en JcJ

| Spécialisation | Liste | Emplacement | Faction | Avant | Maintenant |
| --- | --- | --- | --- | --- | --- |
| Chaman Elemental | JcJ | Bijoux | A | Enriched Seal (271903, 16,0) | Royal Seal of Eldre'Thalas (18471, 18,0) |
| Chaman Elemental | JcJ | Bijoux | H | Darkspear Voodoo Seal (272061, 16,0) | Royal Seal of Eldre'Thalas (18471, 18,0) |
| Démoniste Affliction | JcJ | Bijoux | les deux | Briarwood Reed (12930, 15,0) | Royal Seal of Eldre'Thalas (18467, 18,0) |
| Démoniste Demonology | JcJ | Bijoux | A | Talisman of Arathor (20071, 15,6) | Royal Seal of Eldre'Thalas (18467, 16,2) |
| Démoniste Demonology | JcJ | Bijoux | H | Defiler's Talisman (20072, 15,6) | Royal Seal of Eldre'Thalas (18467, 16,2) |
| Démoniste Destruction | JcJ | Bijoux | les deux | Briarwood Reed (12930, 15,0) | Royal Seal of Eldre'Thalas (18467, 18,0) |

18467 et 18471 étaient absents, avec une puissance des sorts à zéro dans les données. La capture affiche 18 puissance des sorts et 15 résistance nature. À égalité de score avec Weakness Analyzer, l'ordre des deux premiers n'a pas d'effet : les deux sont portés.

### Ensembles 0,5 : 8 cases en JcE

| Spécialisation | Liste | Emplacement | Faction | Avant | Maintenant |
| --- | --- | --- | --- | --- | --- |
| Druide Feral (Bear) | JcE | Tête | les deux | Outlaw's Collar (279253, 82,3) | Feralheart Faceguard (226801, 86,7) |
| Druide Feral (Bear) | JcE | Torse | les deux | Dawn Armor (252483, 75,0) | Feralheart Armor (226804, 100,5) |
| Druide Feral (Cat) | JcE | Tête | les deux | Outlaw's Collar (279253, 24,4) | Feralheart Cap (226792, 27,7) |
| Paladin Protection | JcE | Tête | les deux | Stalwart Helm (250599, 100,1) | Soulforge Faceguard (226989, 107,4) |

Ces pièces n'avaient pas de source dans `main`. Elles ont été lues en jeu et QuestieDB donne leurs vendeurs, Mokvar pour la Horde et Deliana pour l'Alliance.

### Source nouvelle : 3 cases en JcE

| Spécialisation | Liste | Emplacement | Faction | Avant | Maintenant |
| --- | --- | --- | --- | --- | --- |
| Paladin Retribution | JcE | Mains | A | Theramore Gauntlets (271940, 21,0) | Gloves of Holy Might (867, 21,5) |
| Guerrier Fury | JcE | Pieds | les deux | Battleboots of Heroism (226857, 24,0) | Furbolg Berserker's Boots (287033, 25,0) |

- 287033 vient de Blackmaw Berserker et Blackmaw Thrall d'après QuestieDB seul. Le document [sources-inconnues.md](sources-inconnues.md) classe cette voie comme non tranchée (dans le donjon ou en extérieur). À vérifier en jeu.
- 867 vient de Scarlet Abbot et d'Earthen Rocksmasher d'après QuestieDB. C'est une pièce rare liée quand équipée, sans relevé dans Forever.

### Partage et appariement : 5 cases

| Spécialisation | Liste | Emplacement | Faction | Avant | Maintenant |
| --- | --- | --- | --- | --- | --- |
| Chasseur Marksmanship | JcE | Bijoux | H | Rune of the Guard Captain (19120, 11,0) | Royal Seal of Eldre'Thalas (18473, 8,5) |
| Chasseur Survival (Melee) | JcE | Bijoux | H | Rune of the Guard Captain (19120, 14,0) | Royal Seal of Eldre'Thalas (18473, 9,0) |
| Druide Feral (Cat) | JcE | Dos | les deux | Blackveil Cape (11626, 12,7) | Cape of the Black Baron (13340, 14,7) |
| Druide Feral (Cat) | JcE | Épaules | H | Dark Warder's Pauldrons (22241, 17,7) | Darkspear Pauldrons (272105, 24,8) |

- 272105 est l'équivalent Horde de Theramore Pauldrons (271955), premier choix Alliance avec le même score. Seule la liste de la Horde en était privée.
- 13340 est une cape, portable par toutes les classes. Le Druide la reçoit par partage.
- 19120 et 270275 ont les mêmes statistiques (7 toucher, 14 puissance d'attaque). Dans `main`, WoWSims avait mesuré 11 et 14 pour le premier, 7,5 et 8,5 pour le second. L'écart ne tient pas aux objets. Ils forment maintenant une paire, notée 7,5 et 8,5.

## Régressions trouvées et corrigées

Elles venaient du nouveau lot de données, qui a perdu ou doublé des informations. Chacune mettait une mauvaise pièce ou un mauvais libellé devant un joueur.

| Ce que le joueur voyait | Cause | Correction |
| --- | --- | --- |
| Taux de butin disparus sur 343 objets de boss de donjon | ForeverDB marque « vu » sans taux | `corrections.py`, le taux compté est repris |
| Environ 50 premiers choix Chasseur en JcJ faux | La puissance d'attaque était comptée deux fois, la somme étant déjà faite par ForeverDB | `specs.py`, `ranged_power` |
| Armes de rang absentes chez Guerrier Fureur et Protection, et Voleur | Chaque arme n'était listée que pour une classe | `shared_pools.py`, 12 armes partagées |
| Chaman Horde, un bijou JcJ sur trois | Sceaux Alliance et Horde croisés | `uncross_faction_items` |
| Capes de Sergeant sans faction (272578, 272589, 272698, 272699) | Vendeur partagé, rang pris en compte | `FACTION_REWARDS` |
| 279908, 279910, 279912 réservés à la Horde | Une quête sur deux retenue | `verified_sources.json`, quêtes 95925 et 95926 |
| Huit sources relues perdues (276069, 276073, 276434, 284282, 287014, 287020, 287021, 287026) | Écrasées par le nouveau lot | `reported_sources` |
| Skyfury Gauntlets (20133) et Skyfury Helm (20134) sans source ou avec une seule faction | Quête de classe propre à chaque faction | Voir [sources-inconnues.md](sources-inconnues.md) |
| Vendeurs JcJ 32333 et 32334 absents | Noms inconnus, « NPC n » | `ladders.py`, QuestieDB 1.1.7 |
| Puissance des sorts nulle sur 18467, 18471, 270225, 270276 | Donnée absente | `verified_gear.json` d'après la capture |
| Champion's Legplates (250598, forge), Knight's Lance (281296, quête) et sept autres objets traités en récompenses JcJ, donc absents des listes JcE du Paladin Horde (250598 était premier chez Vindicte) | ForeverDB devine un rang d'après le nom (« Champion's », « Knight's », « Scout ») | `corrections.py`, `drop_guessed_ranks` |
| Recettes sans lieu | La nouvelle table ne les place plus | `consumable_lists.py` |

La recherche a aussi trouvé que quinze fichiers de test n'avaient pas d'appel à `unittest.main()` et ne lançaient aucun test en script. Ils le font maintenant.

## Ce qui reste à trancher ou à vérifier

1. **Artisan's Tier**, voir plus haut. La décision change 18 premiers choix.
2. **Pièces de raid sorties des listes.** Avec la phase « Tout », 274 objets (791 entrées), dont Atiesh 22589 et Blade of Vaulted Secrets 21413, n'ont plus de source dans ForeverDB. Ils n'apparaissent qu'avec l'option « Objets sans provenance connue ». `main` les montrait. Les listes pré-raid ne sont pas touchées.
3. **Formules sans lieu** dans ForeverDB : s20023 (bottes, Agilité supérieure), s20024, s20031, s7776. Les sources sans nom passent de 50 à 109 pour « NPC n » et de 53 à 98 pour « Quest n ».
4. **Réputation Darkspear** : 42 pièces n'ont plus leur ligne de réputation dans ForeverDB. L'exigence reste écrite dans `Data/Reputation.lua` pour celles qui sont dans les listes livrées. 91 objets à réputation n'y figurent plus, parce qu'ils sont sortis des listes livrées : ce sont surtout des versions de niveau 28 à 58 des récompenses de champs de bataille, dépassées par des pièces dont la source est maintenant connue.
5. **Chasseur** : les poids Précision passent de 1,3 à 1,18 pour le toucher. L'enchantement de tête Arcanum of Rapidity (i18329) n'est plus dans la liste Chasseur de ForeverDB, remplacé par i11647.
6. **Pièces non mesurées** : 24 à 26 torses de Mage arrivés dans la liste sont montrés sans score. 13167 et 13372 ne sont pas calibrés pour le Féral à deux mains.
7. **Écarts de statistiques** non réglés : 273817 (12 puissance d'attaque manquante), 284262 (−60 puissance à distance).
8. **Faction de 271732 et 271740** : la quête 95682 est notée Horde, le journal ForeverDungeonJournal donne 391 aussi à l'Alliance. 270121 n'a qu'une faction dans les données. `main` disait la même chose.
9. **Source de 287033 et 867**, voir plus haut.
10. **Faction de 250598** : ForeverDB réserve Champion's Legplates à la Horde. Le patron 251450 n'a pas de source, ses trois voisins (251451 à 251453) n'ont pas de faction et le rang Horde venait du nom. `main` disait la même chose. Aucune source locale ne tranche, les Paladins de l'Alliance ne la voient pas.
11. **285254 et 285268** (Scout Ranger's, niveaux 5 et 6) n'ont plus de source une fois le rang deviné retiré. Sans effet au niveau 60.
