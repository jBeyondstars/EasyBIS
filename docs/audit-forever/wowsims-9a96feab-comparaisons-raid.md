# Comparaisons des 82 équipements de raid du 11 décembre 2026

Cette campagne précède l’adoption du boss neutre sur sol sec comme référence DPS. Le suivi des 38 objets, les corrections du simulateur et les rangs révisés figurent dans le [bilan des listes DPS sur boss neutre](phase1-dps-boss-neutre.md).

## Rectification des classements DPS

La relecture des combats archivés a permis de comparer directement les dégâts infligés par deux équipements à chaque tirage. Elle a confirmé le Crystalstring Hornbow pour le chasseur Survie à distance des deux factions et corrigé le premier choix de cape du chasseur Précision Alliance et de jambes du chaman Amélioration Horde. Les résultats restent attachés à la faction, à la spécialisation et aux conditions de chaque essai. [Relecture appariée du 10 décembre](../../_build/raid_dps_archive.py)

Les chiffres historiques des deux campagnes, donnés plus bas, précèdent une correction des profils guerrier. Dans les 752 essais génériques examinés le 10 décembre et les 534 du 11 décembre, le guerrier Armes ne lançait jamais Frappe mortelle et le guerrier Fureur ne lançait jamais Sanguinaire. La rotation tentait continuellement d’appliquer Fracasser armure malgré le débuff d’armure déjà fourni par le raid. Le générateur écarte les 4 663 comparaisons de ces deux spécialisations issues des anciens profils. Les nouveaux essais conservent les débuffs du raid et vérifient que l’attaque de spécialisation touche effectivement la cible. [Règles de classement](../../_build/raid_measured.py) · [Correction de rotation](../../_build/raid_dps_tier_warrior.py)

Trois écarts d’équipement ont été corrigés dans les requêtes ciblées. Les Grips of Fading Life retirent bien 20 en Endurance. Pour Strataspike, la table d’attaque du moteur reçoit 21 points de puissance d’attaque en mêlée et à distance contre les géants. Pour The Tangleclaw, elle reçoit 14 points de dégâts des sorts contre les bêtes. Chaque bonus a été vérifié dans le moteur, en conservant les caractéristiques de la pièce et son enchantement. [Modélisation des trois objets](../../_build/raid_dps_item_model.py)

Les Stillwater Striders doublent leur bonus de critique lorsque le personnage se trouve dans l’eau. Les essais distinguent la cible du terrain et conservent les autres conditions du combat. Pour le félin, la comparaison des six paires hors set donne aux Striders une avance de 0,58 DPS sur leur concurrente la plus proche côté Alliance et 0,80 côté Horde sur sol sec, après 8 000 combats appariés par tenue pour ce duel. [Infobulle de l’objet](https://www.wowhead.com/forever/item=278930/stillwater-striders) · [Comparaison des bottes](../../_build/raid_dps_focus_feet.py)

Les quatre emplacements T1 ont aussi été comparés ensemble pour tenir compte des bonus de deux et quatre pièces. Les 13 pièces T1 initialement affichées comme BiS estimé ont été examinées, ainsi que huit premiers choix hors set concurrencés par du T1. En Félin, les Striders devancent les bottes T1 de 2,22 DPS en Alliance et 2,51 en Horde contre un boss neutre sur sol sec. La tenue garde l’avantage dans les 12 contextes testés par faction, y compris contre un démon et dans l’eau. En Survie à distance, enfiler le plastron T1 avec les épaules T1 apporte environ 7 DPS contre un boss neutre lorsque le chasseur porte Smolderweb’s Eye. Le bijou de la tenue habituelle, Prism of Duality, possède un déclenchement encore incomplet dans le moteur. Cette variante figure donc en note sur les pièces concernées. [Alternatives T1](../../_build/corrections/raid_dps_tier_challengers.json) · [Essais avec équipement de remplacement](../../_build/corrections/raid_dps_tier_context.json)

En Fureur, la rotation corrigée donne au Crystalstring Hornbow environ 1,3 DPS d’avance sur les Wraithfang Knives contre une cible neutre. Contre un mort-vivant, les 9 PA supplémentaires des couteaux inversent le résultat et leur donnent environ 1,6 DPS d’avance. Le détail figure sur les deux objets en jeu. [Comparaisons ciblées des tenues de raid](../../_build/corrections/raid_dps_focus.json)

Le départage des finalistes T1 a utilisé 604 000 combats supplémentaires, avec la même graine pour les tenues comparées et des graines indépendantes de la présélection. Chez le voleur Combat, les quatre pièces Grimstitch ensemble l’emportent de 2,29 DPS en Alliance et 2,03 en Horde sur leur concurrente la plus proche. Chez le voleur Finesse, le masque et les bottes l’emportent ensemble. Le Spiritcaller Headdress a aussi gagné le duel du casque sur la tenue affichée du chaman Élémentaire des deux factions. [Finalistes T1 et substitutions directes](../../_build/corrections/raid_dps_tier_finalists.json)

Les nouveaux gants et anneaux du guerrier Fureur et la nouvelle ceinture du guerrier Armes changent la tenue de référence pour le T1. Sur ces nouvelles tenues, l’ensemble avec Shoulders of Glory et Greaves of Glory gagne contre les autres combinaisons testées sur sol sec face au boss neutre. Le gain *pour la tenue entière* atteint 5,46 et 17,92 DPS en Armes (Alliance puis Horde), 24,55 et 23,13 DPS en Fureur. Selon le profil, les modifications incluent aussi le torse. L’ordre peut varier contre les humanoïdes ou dans l’eau. Les quatre profils conservent donc une recommandation T1 conditionnelle. [Comparaisons sur les quatre tenues guerrier corrigées](../../_build/corrections/raid_dps_joint.json)

Le dernier lot départage neuf listes de bagues ou de capes sur les tenues mises à jour. Il couvre 326 requêtes distinctes, dont 52 déjà disponibles. Six positions supplémentaires reçoivent un rang mesuré. Par exemple, le chaman Élémentaire des deux factions garde Band of the Bound Wyrm avec son casque T1. En Combat, avec Loop of Lingering Echoes, la tenue quatre pièces Grimstitch reste en tête sur sol sec. Dans l’eau contre une cible neutre, Dawn Armor et Stillwater Striders donnent au montage à deux pièces T1 un avantage de 6,09 DPS en Alliance et 4,46 en Horde. Le montage quatre pièces reprend la tête contre un humanoïde. Ces configurations figurent en note en jeu. [Derniers duels et contrôles T1](../../_build/corrections/raid_dps_close.json)

Sur les **698 premiers choix DPS** du PvE de phase 1, **152 restent estimés**, répartis sur **38 objets distincts**. Le décompte inclut les deux factions et compte chaque position de bague ou de bijou. Il y avait 168 positions estimées au départ et 180 après le retrait des comparaisons guerrier invalides. Parmi les limites concrètes, le moteur omet encore le déclenchement de Prism of Duality et utilise une cadence provisoire pour celui d’Abysswalker Greathammer. Pour une égalité ou un changement de gagnant selon la cible, la liste générale conserve aussi sa réserve. [Tenues appliquées par l’addon](../../_build/corrections/raid_dps_outfits.json) · [Inventaire des effets](wowsims-362ce26-inventaire-raid.md)

Après régénération, le chargement du Lua installé confirme les 33 positions certifiées par les comparaisons ciblées dans les listes et les infobulles, en français et en anglais. La comparaison de 348 vues trouve des changements de premiers choix ou de statut dans 18 listes DPS de phase 1. Les 117 tests de l’addon et les 72 tests ciblés passent.

Le plan porte sur 82 nouveaux équipements et 60 profils de classe, spécialisation et faction. Sur les 16 564 tâches natives définies, la sélection conserve les 3 528 substitutions portant sur ces équipements, 2 227 témoins et 292 références. Elle conserve aussi 2 122 témoins du même contexte déjà traités par le nouveau moteur lors de la première passe. La revue porte donc sur 8 169 résultats natifs. Pour les quatre profils de Restauration, 320 substitutions de cette sélection entrent dans le scénario de soins complémentaire. Chaque mesure utilise 2 000 combats. [Révision WoWSims Forever](https://github.com/wowsims/forever/commit/9a96feab5829b3d4a6e62441902de39b2b4b1259)

## Lecture des classements

Chaque comparaison conserve la faction, le profil, la position exacte, l’enchantement, le reste de la tenue et la graine aléatoire. Une bague, un bijou ou une arme en main gauche conserve le partenaire de l’essai. L’écart est calculé combat par combat. Un intervalle simultané à 95 % tient compte du nombre de comparaisons et de mesures dans la même tenue. Les objets que cet intervalle ne départage pas gardent leur incertitude. [Calcul des comparaisons](../../_build/raid_role_measured.py) · [Export du relevé](../../_build/raid_measured_update.py)

| Profil | Conditions nécessaires pour départager deux pièces |
|---|---|
| DPS | Hausse des dégâts par seconde dans la rotation du profil. |
| Tank | Avantage établi sur les dégâts reçus ou la menace. Les autres critères de survie et de menace doivent aussi satisfaire le contrôle, y compris les pics de dégâts, l’endurance, la santé et les décès. |
| Prêtre et paladin soigneurs | Hausse des soins bruts par seconde du profil WoWSims. Le sort prévu par le profil doit avoir effectivement soigné le tank. |
| Druide et chaman Restauration | Hausse des soins effectifs dans Swing Timer, sur quatre personnages blessés selon le scénario enregistré de 120 secondes. Les essais vérifient les soins par sort et la réponse à un témoin de +100 en soins. [Moteur de soins](https://swingtimer.com/v/297f1d5be728/) |

Les listes gardent leurs deux choix d’armes de soin, « débit » pour le bâton +100 soins et « régénération » pour la configuration une main avec Insight. Les cas qui dépendent du déclenchement d’Insight restent en réserve dans Swing Timer. Les deux campagnes conservent leurs propres références et identifiants de tâches. Une ancienne comparaison reste valable après un nouvel essai non concluant. Si un résultat significatif inverse l’ordre de deux pièces, il prime pour cette tenue. Si plusieurs anciens liens forment ensemble une chaîne contradictoire avec le nouveau résultat, les liens contestés sont écartés. Les autres comparaisons restent disponibles.

## Limites du modèle

Les 82 équipements entrent dans au moins un profil. Au contrôle du plan natif, 67 fiches passent la vérification du modèle et 15 portent une réserve.

| Réserve à l’entrée dans le moteur | Objets |
|---|---|
| Effet déclenché, condition ou temps de recharge à confirmer | Wyr’raendor, the Rotcleaver (278217), Yjn’raathma, Sword of the Still Wind (278224), Libram of the Wild Sky (278278), Secare’alas, Edge of Shattering Skies (278461), Hexcalibur (278661) |
| Écart entre l’infobulle du raid et l’objet inclus dans le simulateur | Grips of Fading Life (278239), Strataspike (278614) |
| Condition de zone, déplacement, portée ou effet défensif | Mask of Festering Madness (278237), Sporebloom Bracers (278250), Greathelm of the Colossus (278258), Froststride Sabatons (278316), Gharalis’ Nightmare (278504), Stillwater Striders (278930), Mask of the Dreadmother (278936), The Hanging Thread (278939) |

Sept autres pièces ont des caractéristiques vérifiées dont la valeur varie selon la zone ou la créature. Le classement PvE général conserve cette réserve pour Girdle of Living Granite (278268), Band of the Bound Wyrm (278395), Loop of Lingering Echoes (278433), Deepscar Knucklebreaker (278555), Gemcutter’s Grips (278918), Pulsewalker Boots (278919) et Crown of the Blackmaw (278960).

## Résultats des campagnes

| WoWSims | Mesure complète | Mesure partielle | Essai bloqué | Total |
|---|---:|---:|---:|---:|
| Substitutions portant sur les 82 nouveautés | 2 678 | 614 | 236 | 3 528 |
| Sélection signée, références et témoins compris | 4 979 | 666 | 402 | 6 047 |
| Témoins déjà terminés conservés en plus de la sélection | 1 863 | 129 | 130 | 2 122 |
| Revue native complète | 6 842 | 795 | 532 | 8 169 |

Swing Timer a mesuré 318 substitutions et refusé Strataspike (278614) pour le druide Restauration des deux factions. Ce refus concerne son validateur d’équipement. Les 320 substitutions comprennent 212 essais portant sur 59 nouvelles pièces. Parmi ces 212 essais, 170 fournissent une mesure sans réserve signalée, 40 portent une réserve et 2 sont les refus du validateur. Sur les 318 mesures de l’ensemble du complément, 60 portent une réserve, dont 18 avec Insight. Les écarts de soins restent associés à leur scénario de 120 secondes.

## Comparaisons inscrites dans les listes

Soixante des 82 équipements obtiennent au moins une comparaison significative en PvE général. Les 22 autres correspondent aux 15 fiches à réserve et aux sept objets dépendant de la zone ou de la créature décrits plus haut. Tous les profils disposent d’au moins un résultat concluant. La sélection conserve 2 280 substitutions génériques sur les nouveautés après les contrôles d’équipement et de modèle. [Résultats par profil, emplacement et identifiants d’essai](../../_build/corrections/raid_measured_20261211.json)

| Protocole | Comparaisons significatives de la nouvelle campagne | Dont comparaisons touchant directement une nouveauté | Nouveautés départagées |
|---|---:|---:|---:|
| DPS | 14 648 | 9 645 | 60 |
| Tank | 706 | 512 | 56 |
| Soins bruts WoWSims | 1 583 | 1 049 | 58 |
| Soins effectifs Swing Timer | 647 | 574 | 45 |

Une même pièce peut apparaître dans plusieurs protocoles. Les 17 584 comparaisons de la nouvelle campagne confirment 5 219 orientations du 10 décembre et en ajoutent 12 365. Les 27 264 comparaisons historiques restent disponibles. Au total, le générateur dispose de 39 629 comparaisons distinctes, chacune rattachée à son profil, à son emplacement et, le cas échéant, à sa pièce partenaire.

Par exemple, pour le chaman Restauration Alliance, Headdress of Enduring Faith (278318) apporte 18,88 soins effectifs par seconde de plus que Roostkeeper’s Visage (278273), avec une demi-largeur d’intervalle simultané à 95 % de 0,95. Pour le guerrier Protection Horde, Roostkeeper’s Visage reçoit 12,48 dégâts par seconde de moins et produit 53,10 points de menace par seconde de plus dans leur tenue testée. Les listes affichent un ordre pour chaque rôle.

## Complément en terrain précis

Deux bonus de zone du modèle natif ont fait l’objet de 378 mesures supplémentaires à 2 000 combats, réparties en 126 groupes appariés avec deux témoins chacun. La ceinture Girdle of Living Granite (278268) a été comparée dans 14 tenues de montagne, soit 42 mesures. L’anneau Loop of Lingering Echoes (278433) a été comparé dans 112 tenues en zone hantée, soit 336 mesures. L’activation de chaque bonus a été vérifiée face à un témoin portant les mêmes caractéristiques. Les quatre profils soignés par Swing Timer ne disposent pas de ce scénario de terrain. [Protocole reproductible](../../_build/raid_area_trials.py) · [Contrôles d’activation à 2 000 combats](../../_build/corrections/raid_area_activation_2000.json.gz)

Pour les profils DPS testés en zone hantée, l’anneau dépasse le témoin dans 80 des 176 comparaisons, fait moins bien dans 75 et reste indépartagé dans 21. En montagne, les 16 comparaisons DPS de la ceinture donnent 10 défaites et 6 écarts indépartagés. Les résultats des tanks et soigneurs sont conservés avec leurs propres critères. Le classement PvE général conserve sa réserve pour ces deux objets. [Relevé par tenue et par témoin](../../_build/corrections/raid_area_trials.json)
