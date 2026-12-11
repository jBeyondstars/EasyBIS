# Objets à suffixe absents des listes PvE

**Le 8 décembre 2026, avant la correction des Tearfall Bracers, les 118 objets du catalogue pouvant tirer *of Shadow Wrath* étaient absents des 30 listes PvE au niveau 60.** Le problème touche 12 emplacements. Aux poignets, les Tearfall donnent le plus gros bonus d’Ombre de ces huit variantes. D’autres objets méritent une comparaison en jeu ou en simulation, en particulier l’Archivist Cape, l’Emperor’s Seal et le Runed Ring.

## Couverture des autres suffixes dans les listes livrées

Après intégration des Tearfall +22, le catalogue EasyBIS contient 399 objets, 49 noms de suffixes et 12 195 couples objet/suffixe. Les 30 listes PvE publient un seul de ces couples, les Tearfall *of Shadow Wrath*. **Les 48 autres familles totalisent 12 077 variantes et aucune n’est explicitement classée.** Cinq des 399 identifiants de base figurent dans les listes. Ainsi, on peut y trouver le *Gyth’s Skull* sans y trouver son jet de résistance au Feu. Le catalogue cible les objets de niveau requis 50 ou plus, ainsi que les rares ou mieux dès le niveau requis 45. [Catalogue EasyBIS](../../_build/corrections/random_rolls.json) · [Critères de sélection](../../_build/random_suffix.py)

Le relevé couvre les dégâts par école, la magie toutes écoles, les soins, les caractéristiques simples, la puissance d’attaque, la défense, les résistances, la régénération et les suffixes à plusieurs caractéristiques. Par exemple, 357 objets peuvent tirer *of Healing*, 353 *of Magic*, 296 *of Power*, 192 *of Defense*, 297 *of the Tiger* et 19 *of Concentration*. Un même objet peut tirer plusieurs de ces suffixes. Le script ci-dessous affiche désormais la couverture de chacune des 49 familles avec le nombre de variantes explicitement classées. [Script d’audit](../../_build/audit_random_suffix.py)

| Spécialisation ou usage | Variante absente | Éléments de comparaison pré-raid |
|---|---|---|
| Druide Ours | **Slaghide Gauntlets of the Bear**, 13258/13015 | +15 Force, +15 Endurance et 207 armure au total, dont 100 d’armure bonus. Le jet *of the Monkey* donne +15 Agilité et +15 Endurance sur les mêmes gants. Method recommande le jet Ours en BiS pré-raid et Wowhead retient les deux. Urok Doomhowl, Pic Rochenoire inférieur. [Method](https://www.method.gg/wow-forever/class-guides/feral-tank-druid/bis-gear-and-stats) · [Wowhead](https://www.wowhead.com/forever/guide/classes/druid/feral/bis-gear-tank) |
| Druide Félin | **Supreme Shoes of the Tiger**, 15435/12727 | +14 Force et +14 Agilité sur des bottes en cuir liées quand équipées. Le guide pré-raid cite la famille de bottes vertes *of the Tiger* parmi les choix pour cet emplacement. [Objet](https://foreverchanges.pro/item/15435/supreme-shoes) · [Guide Félin](https://www.wowhead.com/forever/guide/classes/druid/feral/bis-gear-dps) |
| DPS physique en mailles | **Atal’ai Breastplate of Power**, 10784/13022 | 73 puissance d’attaque, dont 22 de base et 51 au suffixe. Le jet *of the Tiger* donne +17 Force, +17 Agilité et conserve les 22 PA de base. Temple englouti. [Jets de l’objet](https://foreverchanges.pro/item/10784/atalai-breastplate) |
| Mage Givre | **Tearfall Bracers of Frozen Wrath**, 13409/13059 | +22 Givre. Sur le profil Gnome de raid, ce jet bat les *Sublime Wristguards* de 2,67 ± 0,24 DPS et les *Sorcerer’s Bindings* de 1,01 ± 0,22 DPS. Sonde WoWSims de 4 096 combats appariés par duel, même équipement et même enchantement, boss de 180 s, graine 4242. Les marges indiquent une erreur standard. |
| Mage Feu | **High Councillor’s Pants of Fiery Wrath**, 10141/12757 | +40 Feu. En Mage Feu, les *Sorcerer’s Leggings* les devancent de 5,21 ± 0,75 DPS. L’écart avec les *Skyshroud Leggings* est trop faible pour les départager (+0,35 ± 0,53 DPS en faveur du jet Feu). [Pantalon](https://foreverchanges.pro/item/10141/high-councillors-pants) |
| Mage Arcanes | **Emperor’s Seal of Arcane Wrath**, 11934/13057 | +24 Arcanes. Le *Channeler’s Ring* le devance de 8,36 ± 0,71 DPS sur le profil testé. [Bague](https://endgametools.com/en/wow-forever/items/11934) |
| Chaman Élémentaire | **Archivist Cape of Nature’s Wrath**, 13386/13087 | +21 Nature et 4 mana/5 s. L’*Arcanoweave Cloak* la devance de 8,38 ± 0,48 DPS. [Cape](https://www.azebott.com/item/13386-archivist-cape) |
| Prêtre Sacré et Discipline | **Master’s Hat of Healing**, 10250/12735, et **High Councillor’s Bracers of Healing**, 10136/12735 | +62 et +33 soins. Avec les poids pré-raid du Sacré, le chapeau marque 62 points contre 60,5 pour le *Mooncloth Circlet*, et les poignets 33 contre 29,4 pour les *Virtuous Bracers*. En Discipline les références marquent 59 et 29,1. Le guide prêtre cite les deux jets. [Guide soins](https://forever-codex.com/classes/priest/healer/) |
| Arme de soin | **Dire Nail of the Prophet**, 10828/13108 | +125 soins, +42 dégâts des sorts, +9 Intelligence et +6 Esprit. Le jet *of Healing* donne les mêmes bonus aux sorts avec +12 Intelligence. Dague d’Eranikus au Temple englouti, utilisable par les prêtres, druides et chamans. [Jets de la dague](https://foreverchanges.pro/item/10828/dire-nail) |
| Défense et résistances | **Emberplate Armguards of Defense**, 11767/12974, et **Gyth’s Skull of Fire Resistance**, 12952/12989 | Les poignets de Lord Incendius ont +9 Défense et +10 résistance Feu. Le casque de Gyth a +15 résistance Feu, +20 Endurance et +9 Défense. Options à évaluer pour un objectif de résistance. [Poignets](https://foreverchanges.pro/item/11767/emberplate-armguards) · [Casque](https://www.azebott.com/item/12952-gyths-skull) |
| Régénération de mana | **Opal Ring of Concentration**, 11980/12738 | 6 mana/5 s. Ses 10,8 points en Prêtre soin le placent loin derrière les bagues de tête. Cet exemple illustre la différence entre une variante absente et une omission qui change une recommandation. [Bague](https://foreverchanges.pro/item/11980/opal-ring) |

Les duels de cette section utilisent les requêtes `requests/dps/MAGE-3.json` (Givre), `MAGE-2.json` (Feu), `MAGE-1.json` (Arcanes) et `SHAMAN-1.json` (Élémentaire) de l’archive du protocole de raid. Chaque duel remplace uniquement l’objet et son suffixe à l’emplacement testé, en conservant l’enchantement. WoWSims exécute les deux requêtes avec `iterations=4096`, `randomSeed="4242"` et `saveAllValues=true`. La comparaison porte sur les différences de DPS combat par combat dans `raidMetrics.dps.allValues`. Les valeurs des prêtres utilisent les pondérations de soin d’EasyBIS. [Profils et protocole](protocole-buffs-raid.zip)

## Rang du jet +22 Ombre après simulation

EasyBIS a testé les Tearfall avec le suffixe natif 13062 sur un boss de raid pendant 180 ± 5 secondes. Pour chacun des huit profils, les 20 000 combats de précision donnent exactement les mêmes dégâts avec le suffixe natif et avec les +22 Ombre ajoutés explicitement au bracelet de base. Le tableau donne le rang dans la liste pré-raid à sources connues, récompenses JcJ désactivées. Le gain de DPS isole le suffixe en conservant le même bracelet et le même enchantement.

| Profil de raid | Position dans la liste Alliance | Position dans la liste Horde | DPS du +22 Ombre, Alliance / Horde |
|---|---:|---:|---:|
| Démoniste Affliction | 1 | 1 | +17,89 / +17,71 |
| Prêtre Ombre | 1 | 1 | +10,82 / +10,66 |
| Démoniste Démonologie | 25 | 24 | +4,22 / +4,28 |
| Démoniste Destruction | 22 | 22 | +5,79 / +5,79 |

Avec les récompenses JcJ activées, les deux versions des *Dryad’s Wrist Bindings* (niveaux requis 60 et 50) précèdent les Tearfall en Affliction. En Prêtre Ombre, les Dryad 60 gagnent d’environ 1,1 à 1,2 DPS. Les Dryad 50 et les Tearfall affichent le même score de 18,5 dans EasyBIS, qui trie les deux en faveur des Dryad. Les duels directs donnent aux Tearfall une avance de 0,22 ± 0,06 DPS en Alliance et de 0,05 ± 0,06 en Horde (erreur standard).

La fenêtre des objets regroupe par défaut les versions des Dryad sous un même nom. Avec les récompenses JcJ incluses, les Tearfall y apparaissent donc sur la deuxième ligne en Affliction et en Prêtre Ombre. L’infobulle numérote les objets individuellement et indique la troisième position.

Sur ces mêmes poignets, le jet *of Magic* donne +18 dégâts des sorts toutes écoles. Face au +22 Ombre, il gagne 9,2 à 9,3 DPS en Démonologie et 7,8 à 8,0 en Destruction sur les rotations testées. Les comparaisons des trois poignets verts à +21 Ombre les placent tous derrière les Tearfall en Affliction et en Prêtre Ombre. Les données conservent les essais des autres jets comme comparaisons. [Mesures par profil et par faction](../../_build/corrections/tearfall_raid.json) · [Requêtes et résultats WoWSims](../../_build/corrections/tearfall-raid-evidence.zip)

## Les huit poignets d’Ombre

La colonne « Ombre » donne la contribution du suffixe aux dégâts des sorts d’Ombre. La capture en jeu confirme les +22 des Tearfall. Les sept autres montants viennent du calcul de WoWSims Forever pour chaque objet. Le suffixe anglais est identique, mais ses quatre identifiants possibles dans le catalogue n’ont pas tous la même valeur.

| Objet | ID | Bonus | Ombre | Autre propriété pertinente |
|---|---:|---:|---:|---|
| Tearfall Bracers | 13409 | 13062 | +22 | +11 résistance Ombre. The Unforgiven, Stratholme |
| High Councillor’s Bracers | 10136 | 12761 | +21 | Tissu |
| Master’s Bracers | 10248 | 12761 | +21 | Tissu |
| Eternal Bindings | 14330 | 12761 | +21 | Tissu |
| Elegant Bracers | 10213 | 12761 | +20 | Tissu |
| Resplendent Bracelets | 14320 | 12761 | +20 | Tissu |
| Flameweave Cuffs | 11766 | 12980 | +19 | +10 résistance Feu. Lord Incendius, Profondeurs de Rochenoire |
| Celestial Bindings | 14311 | 12761 | +19 | Tissu |

Le relevé local compte 51 Tearfall sur 245 victoires contre The Unforgiven et 90 Flameweave sur 421 victoires contre Lord Incendius. Ces comptages regroupent tous les jets de chaque objet. La fréquence du jet Ombre reste inconnue. [Relevé de butin](../../_build/corrections/drops.json)

## Autres pièces à examiner pour Prêtre Ombre et Démoniste

Tous les exemples suivants manquent des listes de Prêtre Ombre, Affliction, Démonologie et Destruction dans la révision auditée. Les valeurs sont celles de WoWSims, arrondies comme dans le moteur. Le gain de DPS dépend de la rotation, des autres pièces et, pour certains objets, du type de cible.

| Pièce et suffixe *of Shadow Wrath* | ID / bonus | Effet attendu | Raison de l’examiner |
|---|---|---|---|
| Emperor’s Seal | 11934 / 13062 | +24 Ombre | Bague de l’empereur Dagran Thaurissan, aux Profondeurs de Rochenoire. Comparer avec le deuxième anneau équipé. |
| Runed Ring | 862 / 13088 | +17 Ombre et +7 dégâts des sorts fixes | Au total +24 pour un sort d’Ombre. Comparer les deux bagues impose de tenir compte des dégâts des autres écoles. |
| Archivist Cape | 13386 / 13088 | +21 Ombre | Butin de l’Archiviste Galford à Stratholme. La Master’s Cloak (10249 / 12761) donne également +21 au suffixe. |
| Atal’ai Gloves | 10787 / 13062 | +27 Ombre et +14 dégâts des sorts contre les humanoïdes | Jusqu’à +41 pour les sorts d’Ombre contre un humanoïde, +27 contre les autres types. |
| Drakestone | 10796 / 13062 | +21 Ombre et +11 dégâts des sorts contre les draconiens | Jusqu’à +32 pour les sorts d’Ombre contre un draconien. Comparer la main gauche à arme principale constante. |
| Master’s Hat et Eternal Crown | 10250, 14332 / 12761 | +40 Ombre | Deux candidats au même emplacement et au même bonus. |
| Master’s Robe et Eternal Wraps | 10254, 14336 / 12761 | +41 Ombre | Gros bonus d’une seule école. Comparer aussi les statistiques et bonus d’ensemble du torse remplacé. |
| Master’s Leggings et Eternal Sarong | 10252, 14334 / 12761 | +40 Ombre | Deux candidats pour les jambes. |
| Lunar Wand | 15283 / 12761 | +13 Ombre | Le suffixe augmente aussi les sorts d’Ombre lancés lorsque la baguette est équipée. |

Les 118 objets se répartissent entre 24 torses, 16 capes, 13 mains gauches, 10 coiffes, 10 jambières, 9 paires de gants, 9 épaules, 8 poignets, 7 ceintures, 7 paires de bottes, 3 baguettes et 2 bagues. Les armures sont en tissu. La disponibilité à une phase donnée et la source précise sont à vérifier individuellement pour les pièces sans butin confirmé.

## Étendue du problème

Le catalogue importé dans EasyBIS retient les objets à partir du niveau requis 50, ou 45 pour les rares et qualités supérieures. Il connaît **12 195 couples objet/suffixe pour 399 objets**. Dans les classements PvE livrés, toutes phases et factions réunies, **395 des 399 identifiants de base sont absents**. Les quatre identifiants présents sont Flaming Band (12926), Gyth’s Skull (12952), Tribal War Feathers (12960) et Dragonskin Cowl (22225). Aucun des 12 195 couples n’est explicitement encodé dans ces listes à la révision de référence. [Catalogue des suffixes](../../_build/corrections/random_rolls.json)

| Suffixe | Objets du catalogue pouvant le tirer | Identifiants absents des listes PvE |
|---|---:|---:|
| of Shadow Wrath | 118 | 118 |
| of Frozen Wrath | 118 | 118 |
| of Fiery Wrath | 118 | 118 |
| of Arcane Wrath | 187 | 187 |
| of Nature’s Wrath | 183 | 183 |
| of Holy Wrath | 227 | 227 |
| of Healing | 357 | 357 |
| of Magic | 353 | 353 |
| of the Bear | 297 | 297 |
| of the Tiger | 297 | 297 |

Un même objet peut tirer plusieurs suffixes. Chaque ligne compte des candidats à contrôler, et leurs effectifs se recoupent. Une partie de ces objets peut être dépassée par des pièces déjà classées.

## Vérification des classements et des effets

L’audit lit les lignes d’équipement PvE `L` et leurs variantes `F` de `Data/Lists.lua`, y compris les identifiants équivalents de l’autre faction. Il compte séparément la présence de l’identifiant nu et celle du couple exact encodé dans le septième champ. Les listes personnalisées, le JcJ et le classement AoE sont hors périmètre. [Format des listes](../../_build/luaout.py)

Avant correction, les simulations historiques des quatre spécialisations ne connaissent, parmi ces 118 identifiants, que le Runed Ring pour Prêtre Ombre (+3,5 DPS), Démonologie (+4,5) et Destruction (+5). Ces scores sont enregistrés pour l’identifiant seul. Dans les mesures par faction du Démoniste, l’anneau porte la mention `random_suffix` avec **zéro combat**. Attribuer ces chiffres au jet +17 Ombre donnerait donc une comparaison erronée. Aucun rang BiS pour les variantes ci-dessus ne découle de cet audit de couverture. [Mesures historiques](../../_build/corrections/simulated.json) · [Mesures par faction](../../_build/corrections/dps_by_faction.json)

Pour les montants, le calcul prend le budget de la version de base (niveau d’amélioration 0) de chaque objet, le multiplie par le coefficient du suffixe, divise par 10 000 et arrondit à l’entier le plus proche. Les Tearfall donnent ainsi 18 × 12 155 / 10 000 = 21,879, soit **+22**. Les Flameweave ont le même budget de 18, mais leur suffixe a un coefficient de 10 296, soit **+19** après arrondi. Le script contrôle aussi les couples autorisés entre les deux bases. [Calcul de référence WoWSims](https://github.com/wowsims/forever/blob/07648faf129cd82f99f4dd9e63b015f59f8ec811/sim/core/item_pseudo_stats_test.go#L78-L112)

Depuis la racine d’EasyBIS, la commande suivante reproduit le constat **avant correction**, affiche le détail des 118 objets et les mesures historiques rencontrées. Sans `--revision`, elle examine les listes présentes dans le dossier de travail. Utiliser le fichier `assets/database/db.json` de WoWSims Forever à la révision `07648faf129cd82f99f4dd9e63b015f59f8ec811`, de SHA-256 `8359fde0310e74dc5c069a53ce30a6768af1c3ec009d5c36995fd6c5e7d7eff7`. [Script d’audit](../../_build/audit_random_suffix.py) · [Données WoWSims](https://github.com/wowsims/forever/blob/07648faf129cd82f99f4dd9e63b015f59f8ec811/assets/database/db.json)

```console
python _build/audit_random_suffix.py chemin/vers/forever/assets/database/db.json --revision 6f178eb
```

## Après intégration des Tearfall

Le même contrôle sur les listes régénérées retrouve le couple 13409 / 13062 dans les listes PvE d’Affliction et de Prêtre Ombre. **117 autres objets éligibles au jet Ombre** restent absents des listes PvE livrées. Les mesures de la comparaison des poignets sont disponibles par spécialisation et par faction. [Résultats et protocole](../../_build/corrections/tearfall_raid.json)

Le 8 décembre, les huit listes de poignets PvE de l’éditeur web ont été réextraites avec la logique de l’addon pour Affliction, Démonologie, Destruction et Prêtre Ombre, Alliance et Horde. L’éditeur présente dix candidats par emplacement. Dans les deux factions, il affiche les *Tearfall Bracers of Shadow Wrath* en première position pour Affliction et Prêtre Ombre. En Démonologie et en Destruction, les dix places reviennent à d’autres poignets. L’infobulle montre les +11 de résistance et les +22 aux dégâts d’Ombre. L’export JSON conserve le suffixe 13062.

Les autres emplacements proviennent de l’instantané `2026-11-17.f52e5099`. Les fiches ajoutées pour les poignets sont les Tearfall Bracers, les Deathmist Bracers et les Cultist’s Cuffs. La fiche de base des Tearfall reprend les lignes capturées en jeu et l’icône 132612 du catalogue. Le contrôle en navigateur a couvert les 16 vues de poignets de ces quatre spécialisations en PvE et en JcJ. [Données de l’éditeur](../bis-editor/data.js) · [Générateur de l’éditeur](../../_build/web_editor.py)
