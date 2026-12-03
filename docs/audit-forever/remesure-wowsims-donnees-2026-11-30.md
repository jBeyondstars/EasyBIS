# Re-mesure WoWSims sur les données du 2026-11-30

Branche `claude/remesure-wowsims-5e3116`, du 1er au 2 décembre 2026. But : qu'aucune liste PvE simulée des 20 spés à dégâts ne classe un vrai candidat sur un score de remplacement quand le simulateur sait le mesurer.

Une seule file de calcul, priorité « inférieure à la normale » (vérifiée sur le simulateur et sur Python), `GOMAXPROCS=16` (la moitié des 32 cœurs). Erreur à signaler : deux files ont tourné ensemble par mégarde le 1er décembre, de 14 h 05 à 14 h 13 environ.

## Ce qui a été fait, spé par spé

Score d'un objet : les DPS qu'il ajoute au set de référence, l'emplacement vidé, par pas de 0,5. Chaque spé garde la révision du simulateur de son enregistrement : 21377c0, 23dd537 (Voleurs) ou a0c26b17.

| Spé | Révision | Traitement | Temps |
| --- | --- | --- | --- |
| Druide Équilibre | 21377c0 | nouveaux candidats ; contrôle de référence (autre set, mêmes premiers choix) | 192 s |
| Mage Arcanes | 21377c0 | nouveaux candidats ; même référence | 173 s |
| Mage Feu | 21377c0 | nouveaux candidats ; autre set, mêmes premiers choix | 247 s |
| Mage Givre | a0c26b17 | reprise a0c26b17, nouveaux candidats ; même référence | 147 s |
| Chaman Élémentaire | a0c26b17 | reprise, nouveaux candidats ; autre set, mêmes premiers choix | 288 s |
| Chaman Amélioration | 21377c0 | nouveaux candidats ; autre set, mêmes premiers choix | 467 s |
| Guerrier Armes | 21377c0 | nouveaux candidats ; autre set, mêmes premiers choix | 474 s |
| Guerrier Fureur | 21377c0 | nouveaux candidats, puis **re-mesure complète** sur la nouvelle référence (dos, anneaux) | 1 094 s + 1 926 s |
| Chasseur Maîtrise des bêtes | a0c26b17 | reprise, nouveaux candidats ; autre set, mêmes premiers choix ; passe des bijoux refaite puis écartée (même ancre) | 866 s + 19 s |
| Chasseur Précision | a0c26b17 | reprise, nouveaux candidats, re-mesure complète | 521 s + 968 s |
| Chasseur Survie | a0c26b17 | reprise, nouveaux candidats, **re-mesure complète** (Marksman's Girdle 23,8 → 32,3) | 764 s + 1 545 s |
| Paladin Vindicte | a0c26b17 | reprise, nouveaux candidats ; même référence | 695 s |
| Paladin Shockadin | a0c26b17 | reprise, nouveaux candidats, **re-mesure complète** (Justice Spaulders +3,5, Rune Band +7) | 545 s + 1 640 s |
| Prêtre Ombre | a0c26b17 | reprise, nouveaux candidats ; même référence | 170 s |
| Démoniste Affliction | a0c26b17 | reprise, nouveaux candidats ; même référence | 310 s |
| Démoniste Démonologie | a0c26b17 | reprise, nouveaux candidats ; autre set, mêmes premiers choix | 1 632 s |
| Démoniste Destruction | a0c26b17 | reprise, nouveaux candidats ; même référence | 2 711 s |
| Voleur Assassinat | 23dd537 | nouveaux candidats ; contrôle de référence à 1 500/2 000 combats | 3 215 s + 732 s |
| Voleur Combat | 23dd537 | nouveaux candidats ; contrôle de référence à 1 500/2 000 | 4 003 s + 682 s |
| Voleur Finesse | 23dd537 | nouveaux candidats ; contrôle de référence, puis **re-mesure complète** à 1 500/2 000 | 4 878 s + 1 037 s + 2 622 s |

Contrôles de référence des 17 premières spés : 2 h environ, à 3 000/20 000 combats. Lignes par faction : 45 min environ pour 4 949 lignes le 1er décembre, plus 527 lignes le 2 décembre (voir plus bas).

La re-mesure complète de la Précision n'était pas strictement nécessaire selon la règle (l'ancre des bijoux n'a pas bougé). Elle est gardée parce qu'elle est valide, à 3 000/20 000. Celle de la Maîtrise des bêtes est écartée : son set de référence porte la paire Devilsaur, et le bonus de la paire y comptait dans chacune des deux pièces.

## Combien de combats, et ce que ça change à la confiance

Jusqu'au 1er décembre au soir, chaque mesure a tourné à 3 000 combats pour le tri large et 20 000 pour départager. Le 2 décembre, l'utilisateur a choisi 1 500 et 2 000 pour la suite. Tout ce qui était déjà mesuré à 3 000/20 000 a été gardé.

Mesures à 2 000 combats, et le nombre réel est écrit dans les fichiers :
- **Voleur Finesse en entier** : enregistrement `iterations` 2000, `iterations_wide` 1500.
- **Les trois contrôles de référence des Voleurs** : recherche à 1 500, les deux sets mesurés à 2 000.
- **Les mains gauches du Chasseur Maîtrise des bêtes et Précision derrière Tooth of the Matriarch (280021)** : 515 lignes, une passe à 2 000. Le `why` de la table le dit.
- **12 nouvelles lignes par faction** : Burst of Knowledge pour le Shockadin ; Deep Fathom Ring et Band of Crimson Light pour la Fureur. Une passe à 2 000, et le `why` le dit aussi.

Verrou rencontré : les tables par faction (`hunter_bm.json`, `dps_by_faction.json`, `caster_trinkets.json`) n'acceptent que 2 000 ou 20 000 combats par ligne (`hunter_bm.py`, et les tests). Ces lignes sont donc à 2 000, pas à 1 500. Il n'a pas fallu tricher : la passe à 2 000 est réelle.

Ce que ça veut dire : à 2 000 combats, l'erreur d'un score est environ 3 fois celle à 20 000 (√10). On le voit dans les contrôles des Voleurs : ±0,9 à ±1,2 DPS sur un gain de set. Dans les listes mesurées à 2 000, deux objets à moins de 2 à 3 DPS l'un de l'autre n'ont pas d'ordre sûr. Au-delà, l'ordre tient. Les valeurs Stormshroud de la Finesse ne sont pas re-mesurées. Ce sont celles du 25 novembre (40 000 combats, même révision, référence qui ne différait que d'un anneau et de deux bijoux), reportées sur les trois pièces et les deux pièces Devilsaur, comme l'utilisateur l'avait décidé.

## Premiers choix qui changent (vue par défaut, pré-raid)

Avant = 287185e, avant la reprise. « Reprise a0c26b1 » : le changement vient de la re-mesure portée ; « nouvelles mesures » : il vient des candidats mesurés ici. † : pièce du Artisan's Tier (voir les points suspects).

**Aucun changement** : Druide Équilibre, Mage Arcanes, Mage Feu, Chaman Amélioration.

**Chasseur Maîtrise des bêtes** : mains Wildstalker's Gauntlets† (29,5/30,5) au lieu de Theramore Gloves / Gauntlets of Accuracy ; bijoux Blackhand's Breadth 14 entre en premier.

**Chasseur Précision** : mains Wildstalker's Gauntlets† 33,5 au lieu de Devilsaur Gauntlets ; taille Marksman's Girdle 27,5 et jambes Plaguehound Leggings 41,5 (reprise) ; bijoux Blackhand's Breadth 16,5.

**Chasseur Survie** : mains Wildstalker's Gauntlets† 36,5 ; jambes Wildstalker's Legguards† 43 ; pieds Windreaver Greaves 48,5, second anneau Painweaver Band, main droite Arcanite Reaper (reprise) ; bijoux Blackhand's Breadth 16,5 devant Behemoth Bones.

**Mage Givre** : Manaflare† aux épaules, jambes et pieds ; main droite Elemental Mage Staff 131,5 (reprise), donc plus de main gauche.

**Paladin Vindicte** (reprise seule) : Battleborn Armbraces, Theramore Gauntlets (Alliance), Elemental Focus Band, Hand of Justice.

**Paladin Shockadin** : Justice† aux épaules, mains et pieds ; le reste vient de la reprise (Lionheart Helm, Mark of Fordring, Timbermaw Tunic, Destiny) ; bijoux Horde Blackhand's Breadth 8,5 en second.

**Prêtre Ombre** : pieds Treads of Conviction† ; Alanna's Embrace (Horde) et Book of the Dead (reprise).

**Voleur Assassinat et Combat** : pieds Grimstitch Boots† 17/18,5 devant Darkmantle Footpads (0,5 DPS d'écart) ; Blackhand's Breadth second bijou.

**Voleur Finesse** : cou Amulet of the Darkmoon 16,5 à égalité avec Mark of Fordring ; bijoux Blackhand's Breadth 9 et Behemoth Bones 8,5 ; Hand of Justice passe de 9,5 à 7,5. Ces trois changements tiennent dans l'erreur de 2 000 combats.

**Chaman Élémentaire** : mains Skyfury Gauntlets 34 ; pieds Spiritcaller Boots† ; bijoux Royal Seal of Eldre'Thalas en second ; le reste vient de la reprise.

**Démonistes** : Demonheart† aux épaules (les trois) et aux jambes (Démonologie, Destruction) ; Royal Seal of Eldre'Thalas second bijou (Affliction, Démonologie) ; Book of the Dead en main gauche (reprise : son squelette est maintenant simulé, d'où la note scindée Prêtre/Démoniste).

**Guerriers** : Blackhand's Breadth second bijou ; Hand of Justice 18 pour la Fureur après sa re-mesure complète.

Le détail ligne par ligne est dans `_build/dist/remeasure-20261201/compare.txt` (ignoré par git).

## Ce qui reste une estimation, et pourquoi

- **Absent du simulateur** : surtout les pièces du set de donjon 2 (Beastmaster's, Sorcerer's, Soulforge, Darkmantle, Deathmist, Heroism, Five Thunders), plus Gloves of the Greatfather et Virtuous Belt. Elles n'existent que dans la base des restes (leftover) et WoWSims ne les connaît pas.
- **Effet non simulé** : Treant's Bane (Maîtrise des bêtes, Amélioration), Counterattack Lodestone, Devilsaur Tooth, Zarla's Snack Pouch, Truefaith Vestments, Brewmancer Nightcap, Zandalarian Shadow Mastery Talisman, Runeblade of Baron Rivendare, Cannonball Runner.
- **Taux de proc supposé** : Teebu's Blazing Longsword (Fureur).
- **Bonus aléatoire** : Flaming Band (Feu). Les objets à suffixe aléatoire restent hors de cette re-mesure.

## Cas limites (pas de re-mesure complète déclenchée)

- **Voleur Assassinat, à distance** : sur la référence trouvée, Satyr's Bow 8,2 contre Deep Jungle Rifle 5,9 au plus. C'est environ 2 à 3 erreurs types à 2 000 combats, sur un emplacement de statistiques. La liste garde Deep Jungle Rifle premier (6,5 contre 6,0). C'est le seul cas proche du seuil : une re-mesure complète de l'Assassinat coûterait environ 45 min à 1 500/2 000.
- **Voleur Assassinat, anneaux** : Tarnished Elven Ring 12,6 contre Blackstone Ring 12,5, donc du bruit.
- **Voleur Finesse** : pieds Darkmantle 19,2 contre Grimstitch† 18,0, puis cou et bijoux (voir plus haut).
- **Chaman Élémentaire** (pieds, anneaux), **Mage Feu** (pieds), **Maîtrise des bêtes** (main gauche) : écarts dans le bruit.

## Points qui semblent faux

- **Artisan's Tier** (72 pièces) : un seul objet peut être porté et son réactif n'a aucune source. Ces pièces sont mesurées comme les autres, mais tenues hors des sets de référence. Elles prennent maintenant la tête de plusieurs listes (marque †). Il faut une décision : les montrer telles quelles, les marquer, ou les écarter.
- **Armes JcJ sans faction** : 18876, 18877, 23456 et 23467 n'ont pas de faction dans les données, donc les deux factions voient les deux versions.
- **Lord Sakrasis' Scepter (5028)** : WoWSims lui donne un proc de remplissage (+47 DPS pour l'Arcane). Mesuré sans cet effet.
- **Objets connus seulement dans la base des restes** : d'anciennes lignes par faction mesurent des armes de bas niveau sur leur seul enchantement (Jade Serpentblade 3,3 DPS).
- **Paire Devilsaur des Chasseurs** : une référence qui porte la paire compte le bonus dans chacune des deux pièces. C'est pour cela que la re-mesure complète de la Maîtrise des bêtes est écartée.
- **Contextes avec 274753** : ils restent sur 3289d831, une révision plus ancienne que le reste de leur table.
- Les main-gauches refusées derrière 280021 (environ 26 par contexte) n'existent que dans la base des restes et restent sans ligne.

## Ce qu'apporterait une re-mesure complète sur a0c26b17

Neuf spés sont encore sur une révision ancienne : Druide Équilibre, Mage Arcanes et Feu, Chaman Amélioration, Guerrier Armes et Fureur (21377c0), les trois Voleurs (23dd537). Une re-mesure sur a0c26b17 leur donnerait les taux de proc relus dans les journaux, les règles d'élixirs, les corrections de rotation, et une référence recherchée à nouveau. Toutes les listes seraient alors sur le même simulateur. Les premiers choix bougeraient sans doute plus pour les Voleurs : entre 21377c0 et 23dd537, la référence du Combat avait déjà perdu 34 DPS.

Coût estimé, une file à 16 threads, à 1 500/2 000 combats : environ 1 h par Voleur (recherche comprise), 20 à 30 min par Guerrier, 10 min pour l'Amélioration, quelques minutes pour le Druide et les Mages, donc 4 à 5 h en tout. Il faut compter le double ou plus à 3 000/20 000. Rien n'a été lancé.

## Anneaux de The Watchers (ajout du 2 décembre)

L'utilisateur pense que la réputation The Watchers (faction 2819, 15 anneaux de 275968 à 275984) ne sera accessible qu'à la sortie des raids, le 9 décembre. C'est son avis, pas une observation en jeu.

- **Contrôles de référence** : ils ne changent pas. La vue par défaut cachait déjà ces anneaux, marqués « sans source confirmée » (`reputations.unconfirmed_watcher_ring`). Tous les contrôles, ceux du 1er décembre comme ceux des Voleurs du 2, sont donc partis d'un set sans anneau de The Watchers. Les refaire avec la faction rattachée au raid donne les mêmes sets pour le Druide Équilibre, le Chaman Amélioration, le Guerrier Armes et le Voleur Assassinat. Les écarts restent dans le bruit de 2 000 combats (moins de 1 DPS : Elemental Focus Band, Mantle of the Timbermaw, Chain of The Five Thunders, Ironfeather Leggings, Ring of Demonic Guile, Brain Hacker, Heart of Wyrmthalak). Le Voleur Combat a été arrêté en route parce qu'il refaisait à l'identique la mesure du matin. Aucune re-mesure complète n'en découle.
- **Ce qui reste** : les enregistrements du Druide Équilibre, des Voleurs Assassinat et Combat, du Chaman Amélioration et du Guerrier Armes ont toujours un anneau de The Watchers dans leur set de référence. Les scores des autres anneaux y sont mesurés à côté de lui. Leur ordre ne change pas sans lui, d'après les contrôles.
- **Rattachement à la phase des raids** : commité à part (5f1aa36). `phases.RAID_FACTIONS[2819] = NEW_RAID` : les 15 anneaux quittent la phase pré-raid, sources inconnues comptées ou non, et restent dans la phase des raids derrière l'option des sources inconnues. Une première tentative a été refusée par la construction, parce que `corrections/aoe.json` et `aoe_dungeon.json` mettaient 11 de ces anneaux parmi les candidats pré-raid (136 entrées dans chaque fichier). Ces 11 anneaux rejoignent donc `aoe_combined.ARCHIVED_ONLY_ITEMS`, comme Ring of the Eternal Flame : mesurés, mais plus montrés. Ce fichier n'est pas dans les empreintes des archives AoE, et aucun fichier verrouillé n'a été touché.
- **Ce que ça déplace** : rien dans les vues par défaut et JcJ des 20 spés à dégâts, où ces anneaux étaient déjà cachés. Dans les listes de donjon (AoE), un anneau de The Watchers était en tête des doigts dans 25 listes de `aoe.json` et 27 de `aoe_dungeon.json` (Mages, Démonistes, Druide Équilibre, Chaman Élémentaire, Voleurs, Guerriers, Shockadin, Amélioration). C'est maintenant l'anneau mesuré suivant qui passe en tête.
- **Ce qui attend la campagne AoE** : quatre comparaisons de doigt prennent encore un anneau de The Watchers comme compagnon fixe (`pairedItem`) : DRUID 4 (275981) et PRIEST 3 (275973), Alliance et Horde, dans les deux scénarios. La construction les accepte, parce que le compagnon vient du profil et non de la phase. Leurs anneaux restent donc mesurés à côté d'un anneau qu'un joueur pré-raid ne peut pas avoir, et il faudra les re-mesurer avec un autre compagnon.
- **Tests réalignés** : `test_generator` (les anneaux passent seulement en phase de raid), `test_ui` (la fenêtre les montre en phase 1) et `test_addon` (l'exemple « meilleur choix sans source connue » saute les listes vides). Les 42 suites passent.
