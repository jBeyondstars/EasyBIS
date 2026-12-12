# Revue des classements de phase 1 du 12 décembre 2026

## Complément du 12 décembre sur les armes du guerrier

Ce complément remplace les conclusions préliminaires sur les guerriers Armes et Fureur ci-dessous. Les projections proportionnelles plaçaient Sorlandris en tête dès qu’un filtre empêchait de retrouver la tenue de référence. En Fureur, Beastbreaker passait devant Persuader même avec les filtres par défaut.

Les [essais de main droite](../../_build/corrections/warrior_main_20261212.json) comparent 14 armes Armes et 8 armes Fureur sur un boss neutre, avec 4 000 combats par arme et par faction. Le moteur WoWSims Forever 9546fde utilise les rotations corrigées de Frappe mortelle et Sanguinaire. Chaque comparaison conserve les autres objets, les enchantements et la même graine aléatoire. Les rangs sont appliqués en PvE phase 1, aussi quand le joueur élargit les sources. Les objets supplémentaires de ces filtres ne sont pas couverts par la simulation.

| Écart moyen en DPS sur la tenue testée | Alliance | Horde |
|---|---:|---:|
| Destiny devant Sorlandris | 126,1 | 126,3 |
| Destiny devant Abysswalker Greathammer | 63,2 | 63,6 |
| Abysswalker Greathammer devant Sorlandris | 62,9 | 62,7 |
| Persuader devant Beastbreaker | 50,3 | 49,2 |
| Persuader devant Deepscar Knucklebreaker | 5,8 | 6,4 |

Les lignes Fureur proviennent de la [confirmation indépendante](../../_build/corrections/warrior_fury_confirm_20261212.json) de 16 000 combats par arme et par faction avec Stormwraith’s Talon en main gauche. La masse Persuader frappe à 89–167 en 2,8 s contre 62–117 en 1,9 s pour Beastbreaker. Les 15 PA conditionnelles de Beastbreaker ne s’activent pas sur le boss neutre. Les procs restent dépendants du modèle du simulateur, notamment celui d’Ironfoe. Ces comparaisons ne tranchent pas le classement de la main gauche.

Les [comparaisons de tenues](../../_build/corrections/warrior_outfits_20261212.json) utilisent 6 000 combats par configuration et confirment les quatre tenues complètes en partant du nouveau classement. Le [contrôle des ceintures](../../_build/corrections/warrior_waist_20261212.json) avec Persuader couvre 64 000 combats par ceinture et par faction. L’intervalle Alliance reste dans la marge de ±1 DPS. Côté Horde, il va de +0,13 à +1,29 DPS pour 279497. L’ex æquo n’est donc plus certifié et l’avance minimale ne dépasse pas le seuil de 1 DPS pour changer le premier choix.

Le [script de reproduction](../../_build/warrior_main.py) demande le moteur et les profils archivés. Le générateur normal lit uniquement les résultats enregistrés.

## Périmètre

Comparaison avec Easy BIS 1.13.5 (`0550c28`). Les listes ont été lues par le code Lua de l’addon, alternatives activées, avec les filtres par défaut. Les 29 spécialisations actives, les deux factions et les deux modes représentent 116 listes de 15 emplacements, soit 1 740 emplacements par phase. La comparaison isole les changements de classement de ceux du catalogue de butin en cours de mise à jour.

Les revues récupérées couvraient 21 spécialisations distinctes. Le contrôle automatisé couvre les 29, y compris les quatre druides, le chasseur Maîtrise des bêtes, le chaman Amélioration et les démonistes Démonologie et Destruction. Il vérifie les identifiants affichés, les restrictions de faction, les doublons, les armes à deux mains en main gauche et les écarts de statistiques entre objets comparables. Les 5 449 lignes d’objets de phase 1 incluent les alternatives et les répétitions entre listes. Aucun doublon dans un même emplacement, objet de faction adverse ou arme à deux mains en main gauche n’a été trouvé. La ceinture 272403 est aussi vendue par Pix Xizzix, sa disponibilité pré-raid est donc justifiée.

## Changements des premiers choix PvE

Les changements sont les mêmes pour les deux factions, soit 16 emplacements au total. Les chiffres ci-dessous sont des scores internes de classement sur le profil de référence. Les projections ne constituent pas de nouvelles mesures en combat.

| Spécialisation | Emplacement | Avant | Après |
|---|---|---|---|
| Voleur Assassinat | Main droite | Secare’alas (278461) | Felstriker (12590) |
| Mage Arcanes | Main droite | Eventide Blade (278221) | Sageblade (22383) |
| Mage Feu | Main droite | Eventide Blade | Sageblade |
| Mage Givre | Main droite | Eventide Blade | Sageblade |
| Mage Feu | Anneaux | 272406 et 22339 | 278395 et 272406 |
| Mage Givre | Anneaux | 22339 et 272406 | 278395 et 22339 |
| Démoniste Affliction | Main droite | Eventide Blade | Dream’s Divide (279513), estimation |
| Druide Équilibre | Main droite | The Tangleclaw (278668) | Dream’s Divide, estimation |

Les choix de tête JcJ sont inchangés. Les 1 740 emplacements pré-raid gardent leurs objets, leur ordre et leurs scores.

## Anomalies corrigées

- **Armes.** Le rapport entre gain simulé et budget de statistiques multipliait aussi la valeur de base du passage d’une main vide à une arme. Le [générateur](../../_build/raid_estimates.py) utilise désormais la médiane des pentes entre armes voisines de même famille, puis la médiane des projections à partir de ces armes. En Givre, Eventide Blade passe de 138 à 115 face à Sageblade à 117. En Équilibre, The Tangleclaw passe de 706,5 à 141,5. Les alternatives changent aussi pour le paladin Shockadin, le chaman Amélioration et la main gauche du voleur Assassinat.
- **Anneaux de lanceur de sorts.** Band of the Bound Wyrm (278395) apporte 14 de puissance des sorts et 12 de toucher contre 13 et 10 pour Rune Band of Wizardry (22339), avec 15 d’endurance contre 7. Le bonus contre les démons est exclu. Quand la puissance des sorts augmente sans perdre de statistique pondérée, le score estimé dépasse celui de l’anneau de référence d’au moins un pas de classement. Ce pas de 0,5 ne quantifie pas le gain réel.
- **Armure.** Le [calcul des scores](../../_build/ladders.py) inclut désormais l’armure bonus séparée de l’armure de base sur 18813, 278207, 278238, 278258, 278920, 279511 et 279518. Les Rootsilk Cuffs passent de 51,1 à 54,4 pour Discipline et de 52,6 à 55,9 pour Sacré en JcJ. Les 110 points supplémentaires ne changent pas le premier choix.
- **Notes.** La note Stormshroud d’Assassinat ne vise plus les gants Diablosaure (15063). En Combat, le commentaire sur les quatre pièces Grimstitch vise les pièces 280876 à 280879 et l’alternative 278930. L’anneau 278433 conserve sa propre note de terrain.

## Intégration du catalogue du 12 décembre

La mise à jour parallèle du butin ajoute notamment 21 équipements. Sur quatre profils, introduire directement les nouvelles estimations en tête faisait perdre les comparaisons des 17 emplacements des deux factions. Les objets suivants restent donc des alternatives estimées dans ces seuls cas, en attendant une nouvelle comparaison sur la tenue complète.

| Profil | Objets à mesurer |
|---|---|
| Guerrier Armes | Bearclaw Bracers (278322) |
| Voleur Combat, main gauche | Amalgamation Splitter (280207) et Sacred Glade Talwar (278447) |
| Prêtre Ombre et Démoniste Démonologie | Leggings of Overwhelming Power (279495) |

La protection est définie dans `PENDING_REPLAY`. Vérifier ces entrées lors de la prochaine campagne et retirer celles que les nouvelles mesures couvrent. La note du Marteau en sulfuron (17193) a été retirée, car le nouveau catalogue le fait sortir de toutes les listes conservées et une note sans objet bloque la génération.

## Signalements conservés ou à confirmer

| Sujet | Décision et motif |
|---|---|
| Tenues simulées | Pour les 12 spécialisations disposant de [transitions de tenue](../../_build/corrections/raid_dps_outfits.json), conserver la calibration des armes et anneaux qui sert de point de départ. Changer les armes seules rompait notamment les comparaisons d’armure du guerrier et du voleur. Les 24 tenues finales sont vérifiées sur les 17 positions, suffixes compris. Une nouvelle campagne reste nécessaire pour recalibrer ces profils, notamment Chaman Élémentaire, Voleur Combat et Finesse, Démoniste Démonologie et Destruction. |
| Chasseur | En Maîtrise des bêtes et Précision, les caractéristiques brutes favorisent Crystalstring Hornbow (278666) face à Featherstorm Longbow (278219). Storm Shot et la vitesse empêchent de déduire le rang des seules statistiques. En Survie, comparer de nouveau Dawn Armor et Wildstalker avec le toucher de la tenue finale. |
| Toucher et effets | Pour Prism of Duality (278304) contre Smolderweb’s Eye (13213), deux points de toucher supplémentaires peuvent être sans effet au plafond. La fréquence du déclenchement reste incertaine. Même réserve pour Skyshatter sur Secare’alas et l’invocation du grimoire 17067. Voir le [bilan des effets](phase1-dps-boss-neutre.md). |
| Ensembles et suffixes | Les épaules Stormshroud (15058) dépendent du bonus d’énergie. Les poignets Tearfall (13409) et la bague 275977 doivent être comparés avec leur suffixe. Les statistiques de base seules ne justifient pas de permutation. Les paliers Conviction et les alternatives Virtuous restent à confronter à une tenue complète. |
| Guerrier et paladin | Conserver les résultats sur tenue complète pour Destiny et les choix de Vindicte. Les anciennes rotations génériques du guerrier sont exclues par [raid_measured.py](../../_build/raid_measured.py). Les écarts de toucher entre factions et la valeur de l’expertise en Protection demandent un contrôle sur le même profil. |
| Soigneurs | Hammer of Revitalization et Milli’s Lexicon apportent ensemble 11 MP5. L’objectif de régénération classe d’abord le MP5 et l’Esprit, puis les soins. Matron’s Call et Despair’s End offrent plus de soins mais ne gagnent pas sur ce critère. La préférence explicite des prêtres reste en place. |
| Disponibilité | Une source non observée ne prouve pas l’absence d’un objet. La disponibilité des récompenses de Silithus, les sources de patrons et les conditions des variantes JcJ doivent être vérifiées en jeu avant toute exclusion. |

Les [tests de régression](../../_build/tests/test_raid_estimates.py) couvrent la calibration, les anneaux, l’armure bonus et les tenues simulées. Les vérifications d’interface utilisent le banc Lua hors jeu. Aucune nouvelle campagne WoWSims n’a été exécutée.

## Liste finale des changements de BiS avec le catalogue du 12 décembre

Le cumul des corrections et des nouveaux objets modifie 52 emplacements PvE et 32 en JcJ, factions comptées séparément. Les 5 451 lignes de phase 1 ont été contrôlées à nouveau. En pré-raid, les identifiants et leur ordre sont inchangés. Les scores ou indicateurs de 28 emplacements PvE évoluent.

Les nombres sont les identifiants des objets dans l’ordre affiché. Les lignes communes aux deux factions sont regroupées.

| Mode | Spécialisation | Emplacement | Faction | 1.13.5 | Après intégration |
|---|---|---|---|---|---|
| PvE | Chaman Restauration | Poignets | Les deux | 13969 | 278505 |
| PvE | Chaman Restauration | Épaules | Les deux | 278942 | 278481 |
| PvE | Druide Ours | Pieds | Les deux | 278503 | 278409 |
| PvE | Druide Ours | Taille | Les deux | 226797 | 278497 |
| PvE | Druide Restauration | Pieds | Les deux | 13954 | 278501 |
| PvE | Druide Restauration | Poignets | Les deux | 278434 | 278505 |
| PvE | Druide Restauration | Épaules | Les deux | 280976 | 279487 |
| PvE | Druide Équilibre | Main droite | Les deux | 278668 | 279513 |
| PvE | Démoniste Affliction | Jambes | Les deux | 22342 | 279495 |
| PvE | Démoniste Affliction | Main droite | Les deux | 278221 | 279513 |
| PvE | Mage Arcanes | Main droite | Les deux | 278221 | 22383 |
| PvE | Mage Feu | Anneaux | Les deux | 272406, 22339 | 278395, 272406 |
| PvE | Mage Feu | Main droite | Les deux | 278221 | 22383 |
| PvE | Mage Givre | Anneaux | Les deux | 22339, 272406 | 278395, 22339 |
| PvE | Mage Givre | Main droite | Les deux | 278221 | 22383 |
| PvE | Paladin Sacré | Poignets | Les deux | 278657 | 278505 |
| PvE | Paladin Sacré | Épaules | Les deux | 278942 | 278481 |
| PvE | Prêtre Discipline | Distance | Les deux | 278305 | 278667 |
| PvE | Prêtre Discipline | Pieds | Les deux | 226952 | 278501 |
| PvE | Prêtre Discipline | Poignets | Les deux | 226949 | 278505 |
| PvE | Prêtre Discipline | Tête | Les deux | 226947 | 280918 |
| PvE | Prêtre Sacré | Distance | Les deux | 279246 | 278667 |
| PvE | Prêtre Sacré | Pieds | Les deux | 226952 | 278501 |
| PvE | Prêtre Sacré | Poignets | Les deux | 226949 | 278505 |
| PvE | Prêtre Sacré | Tête | Les deux | 226947 | 14140 |
| PvE | Voleur Assassinat | Main droite | Les deux | 278461 | 12590 |
| JcJ | Chaman Amélioration | Pieds | Horde | 272538 | 278409 |
| JcJ | Chaman Amélioration | Pieds | Alliance | 274183 | 278409 |
| JcJ | Chaman Restauration | Poignets | Horde | 273347 | 278505 |
| JcJ | Chaman Restauration | Poignets | Alliance | 274209 | 278505 |
| JcJ | Chaman Restauration | Épaules | Les deux | 278942 | 278481 |
| JcJ | Druide Félin | Taille | Horde | 272521 | 278497 |
| JcJ | Druide Félin | Taille | Alliance | 272756 | 278497 |
| JcJ | Druide Ours | Taille | Horde | 272521 | 278497 |
| JcJ | Druide Ours | Taille | Alliance | 272756 | 278497 |
| JcJ | Druide Restauration | Poignets | Alliance | 273397 | 278505 |
| JcJ | Druide Restauration | Poignets | Horde | 273417 | 278505 |
| JcJ | Guerrier Armes | Poignets | Horde | 272511 | 278322 |
| JcJ | Guerrier Armes | Poignets | Alliance | 272790 | 278322 |
| JcJ | Guerrier Fureur | Poignets | Horde | 272511 | 278322 |
| JcJ | Guerrier Fureur | Poignets | Alliance | 272790 | 278322 |
| JcJ | Mage Arcanes | Mains | Les deux | 273905 | 278407 |
| JcJ | Mage Feu | Mains | Les deux | 273905 | 278407 |
| JcJ | Mage Givre | Mains | Les deux | 273905 | 278407 |
| JcJ | Paladin Sacré | Poignets | Les deux | 278657 | 278505 |
| JcJ | Paladin Sacré | Épaules | Alliance | 273334 | 278481 |
| JcJ | Paladin Sacré | Épaules | Horde | 274255 | 278481 |
| JcJ | Paladin Vindicte | Poignets | Alliance | 272778 | 278322 |
| JcJ | Paladin Vindicte | Poignets | Horde | 274234 | 278322 |
| JcJ | Prêtre Discipline | Poignets | Alliance | 273425 | 278505 |
| JcJ | Prêtre Discipline | Poignets | Horde | 273430 | 278505 |
| JcJ | Prêtre Sacré | Poignets | Alliance | 273425 | 278505 |
| JcJ | Prêtre Sacré | Poignets | Horde | 273430 | 278505 |
