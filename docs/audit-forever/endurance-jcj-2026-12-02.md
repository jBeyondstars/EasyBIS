# Le poids de l'Endurance en JcJ après les correctifs du 1er décembre 2026

Revue du 2 décembre 2026, branche `claude/endurance-pvp-c86625`, partie de `foreverdb-update` (287185e, données ForeverDB du 30 novembre).

**En bref.** Le patch donne 15 points de vie par point d'Endurance au lieu de 10. Les objets n'ont pas plus d'Endurance qu'avant. Le poids JcJ de l'Endurance de chaque spécialisation est multiplié par **1,5**, le rapport entre ces deux chiffres. C'est ton choix du 2 décembre, préféré à une hausse plus faible de 11 à 18 % (section 3). Avec les réglages par défaut, **208 premiers choix JcJ changent sur 900 cases**, et aucune liste JcE ne change.

Pour reporter sur `main` : le changement de poids tient dans deux commits, `66d5e35` (le mécanisme et la première version) et `6a7a33f` (×1,5). Ils ne contiennent ni test ni documentation et sont à reprendre ensemble. Sur `main`, qui a des données plus anciennes, il faut reconstruire `Data/` après les avoir appliqués.

## 1. Ce que le patch a changé

Source : notes officielles de Blizzard, [WoW: Forever Hotfixes – December 1, 2026](https://news.blizzard.com/en-us/article/24315281/wow-forever-hotfixes-december-1-2026), sections *Classes* et *Player versus Player* (l'article est mis à jour au fil des correctifs, relu le 2 décembre).

- **Endurance** : 15 points de vie par point d'Endurance au-delà de 20, contre 10 avant. Aucune exception de classe, de niveau ou de forme n'est mentionnée.
- **Objectif annoncé** : réduire la létalité des pics de dégâts en JcJ. Blizzard estime la hausse de vie à environ 25 % pour un personnage en montée de niveau et à environ 35 % pour un niveau 60 en équipement de donjon ou d'honneur.
- **Dans le même correctif** : +25 % de soins des bandages, de la nourriture et des potions de soins, +25 % de mana des boissons, +10 % de dégâts des ennemis dans les donjons de niveau 50 et plus, +20 % de dégâts des ennemis en extérieur. Aucun changement des dégâts, des soins ou de l'armure des joueurs.

**Les objets n'ont pas changé.** ForeverDB a publié de nouvelles données le 2 décembre (`2026-12-02.5bdca88c`). Comparées à celles du 30 novembre, l'Endurance de 2 objets sur 11 965 change, deux pièces récentes sans rapport avec le patch (Ring of Power Regulation +8, Runemender's Seal +4). Ce n'est donc pas une question de données périmées mais de poids. **ForeverDB n'a pas changé ses poids** : les 30 profils JcJ des données du 2 décembre sont identiques à ceux du 30 novembre. WoWSims Forever compte toujours 10 points de vie par point (`sim/core/base_stats.go`, commit d71e9a0973).

## 2. D'où venait le poids de l'Endurance en JcJ

- **ForeverDB** fixe les poids de ses 27 spécialisations (`GearFinder.lua`, profil `pvp`). L'Endurance y vaut 0,75 (Précision) à 1,3 (Paladin Protection, Démonologie), à côté d'une puissance des sorts ou d'une Force à 1,0. Aucune source ne justifie ces valeurs : ce sont des choix de ForeverDB, faits pour 10 points de vie par point.
- **Easy BIS** n'avait jamais changé ce poids. Les trois spécialisations qu'il ajoute le recopient : le Félin reprend le profil JcJ de l'Ours (1,1), la Survie à distance celui de la Survie (0,9) et le Shockadin les 1,0 que ForeverDB donne aux Paladins Sacré et Vindicte (`shockadin.FOREVERDB_PVP_STAMINA`).
- **Ce que le patch ne touche pas** : l'armure du Shockadin portée à 0,05 (`06d4202`, choix de l'auteur pour la plaque en JcJ), la puissance d'attaque contre les humanoïdes, le toucher du Shockadin et le DPS d'arme de l'Arme. Ces réglages ne dépendent pas de la vie et restent en place.
- **Aucun test** ne fixait ces poids. Les audits (`hybrides.md`, `shockadin.md`) citent 1,0 ou 1,1 comme poids du profil JcJ, sans autre justification.

## 3. Les nouveaux poids

Chaque point d'Endurance donne 15 points de vie au lieu de 10 : le poids de chaque spécialisation est multiplié par 15 / 10 = 1,5 (`_build/specs.py`, point 5 et `pvp_stamina`). Le résultat est gardé à trois décimales pour que 0,75 devienne 1,125.

| Spécialisations | Poids avant | Poids après |
|---|---|---|
| Précision | 0,75 | **1,125** |
| Maîtrise des bêtes | 0,8 | **1,2** |
| Survie (mêlée et distance), Voleur Assassinat et Combat, Guerrier Armes et Fureur | 0,9 | **1,35** |
| Équilibre, Druide Restauration, les trois Mages, Paladin Sacré, Vindicte, Shockadin, les trois Prêtres, Voleur Finesse, Chaman Amélioration, Destruction, Guerrier Protection | 1,0 | **1,5** |
| Ours, Félin, Chaman Élémentaire et Restauration, Affliction | 1,1 | **1,65** |
| Paladin Protection, Démonologie | 1,3 | **1,95** |

**Garde-fou.** Le code retient le poids de chaque spécialisation avant le patch (`PVP_STAMINA_BEFORE`). Si ForeverDB change un jour son poids, celui des données est gardé tel quel, pour ne pas compter le patch deux fois. L'en-tête de `Data/Lists.lua` signale le changement.

### L'option écartée : une hausse de 11 à 18 %

La première version de cette revue proposait une hausse plus faible. Une rencontre se gagne quand sa propre vie tient plus longtemps que celle de l'adversaire face à ses dégâts. Ce qui compte pour une statistique est donc la part qu'elle ajoute à sa vie ou à ses dégâts. Or chaque réserve de vie a grossi d'environ un tiers et les dégâts n'ont pas bougé. Le facteur était alors 1,5 × vie avant / vie après, calculé avec la vie de base de chaque classe (WoWSims Forever) et l'Endurance de son set JcJ. Cela donnait 1,10 (Paladin Protection) à 1,18 (Prêtre Sacré). Avec ces sets, la vie montait de 27 à 36 %, proche des 35 % annoncés par Blizzard. Cette version changeait 53 premiers choix sur 900. Tu as préféré ×1,5 le 2 décembre. Elle reste dans l'historique de la branche (`66d5e35`).

## 4. Ce qui bouge dans les listes

La mesure reprend ce que voit un joueur avec les réglages par défaut : phase pré-raid, objets sans source masqués, sans plafond de rang, récompenses JcJ présentes. Elle passe par `ladders.visible_slots`, `weapon_lists` et `picks`, pour 30 spécialisations × 15 emplacements × 2 factions = 900 cases, et compare avec les listes d'avant tout changement d'Endurance. **208 premiers choix changent**, et 529 cases si l'on compte les alternatives. Chaque spécialisation a au moins 4 premiers choix qui changent, et jusqu'à 14 pour la Démonologie. Sur les classements bruts avec un plafond de rang 6, 292 couples spécialisation-emplacement sur 450 changent dans leurs trois premières places.

### Les tendances

| Ce qui change | Où | Avis |
|---|---|---|
| **Talisman of Arathor (Alliance) / Defiler's Talisman (Horde)**, bijou de réputation de champ de bataille à 12 Endurance, entre dans la paire de premiers bijoux | 44 cases de premier choix, 22 spécialisations : Équilibre, Ours, Félin, Maîtrise des bêtes, Survie à distance, les trois Mages, Vindicte, Shockadin, Prêtre Ombre, les trois Voleurs, Chamans Élémentaire et Amélioration, les trois Démonistes, Guerriers Armes, Fureur et Protection (le Paladin Protection l'avait déjà) | **À surveiller** : 12 Endurance valent maintenant 18 points, autant qu'un bijou de dégâts. Il passe devant Weakness Analyzer, Briarwood Reed, Counterattack Lodestone ou Royal Seal of Eldre'Thalas. Son effet à l'utilisation n'est pas compté. |
| Les **pièces d'honneur Premier** (20 à 37 Endurance) remplacent les pièces Field Marshal, Warlord, Marshal ou General | Torse, épaules, mains, poignets, taille, jambes, tête de la plupart des classes | Logique : ce sont des pièces faites pour le JcJ |
| Les pièces de **pur dégât ou pur soin** cèdent la place | Arcanoweave Cloak → Fel Cape (Mages), Belt of the Archmage → ceintures Premier (Mages, Prêtre Ombre, Équilibre), Living Crown → casques Premier (Druide Restauration), Truefaith Vestments → robes Premier (Prêtres Discipline et Sacré) | Logique en JcJ |
| **Anneaux et colliers** : celui qui a le plus d'Endurance passe devant | Blessed Band of Light (Druide et Chaman Restauration, Prêtres), Underworld Band (Ombre, Affliction), Amulet of the Darkmoon (Précision, Vindicte), Artifact Seeker's Pendant (Paladin Protection) | Écarts faibles, les deux pièces se valent |
| **Armes** de la Survie à distance : Grand Marshal's Sunderer (Alliance) et High Warlord's Battle Axe (Horde), à deux mains et 41 Endurance, remplacent l'épée et la hache à une main (7 Endurance chacune) | Survie à distance, deux factions | Plausible : pour un chasseur à distance, l'arme de mêlée ne sert presque qu'à porter des statistiques |
| **Armes** de la Démonologie Horde : High Warlord's War Staff (41 Endurance) remplace High Warlord's Spellblade et Tome of Destruction (14 + 17) | Démonologie, Horde | Logique avec un poids de 1,95, **à regarder** face aux sorts que perd le démoniste |

### Les anciens premiers choix qui disparaissent de l'affichage

La plupart des anciens premiers choix restent en alternative. Ceux qui sortent aussi des alternatives affichées par défaut restent visibles si l'on en demande plus :

- Briarwood Reed (Équilibre, Mages Feu et Givre, Shockadin) et Weakness Analyzer (Élémentaire, Démonologie), bijoux de sorts sans Endurance.
- Counterattack Lodestone (Druides farouches) et Royal Seal of Eldre'Thalas (Démonologie, Guerrier Protection).
- **Stormpike Insignia Rank 6 / Frostwolf Insignia Rank 6 (Paladin Protection)**, remplacé par Enriched Seal à côté du talisman : **à regarder**, l'insigne est un objet de champ de bataille.
- Horn of Ve'han (Paladin Protection, cou), Shifting Cloak (Guerrier Protection, dos), Arcanoweave Cloak (Mages Arcanes et Givre).
- Les armes de la Survie à distance et de la Démonologie Horde citées plus haut, Sentinel's / Outrider's Chain Leggings (Chaman Amélioration).

**Consommables JcJ.** Les rayons nourriture, flacon, parchemin et élixir des listes JcJ sont classés avec les mêmes poids. Ceux qui donnent de l'Endurance montent : Scroll of Stamina IV, les flacons à +30 Endurance (Flask of Natural Accuracy et ses trois pareils, 274273 à 274276) et la nourriture à Endurance (Dirge's Kickin' Chimaerok Chops, Savory Turtle Stew). Flask of the Titans donne une vie maximale fixe, que le patch ne change pas : il reste listé sans rang.

**Aucune liste JcE ne change** : les 434 lignes modifiées de `Data/Lists.lua` sont toutes en JcJ, et les rayons JcE de `Data/Consumables.lua` sont identiques. `Data/Items.lua`, `Data/Notes.lua` et `Data/Reputation.lua` bougent seulement parce que ces fichiers contiennent tous les objets présents dans au moins une liste. 88 objets entrent dans une liste JcJ et 11 en sortent. Les notes « bonus du set » des listes JcE simulées (Mages, Prêtre Ombre, Démonistes, Guerriers Armes et Fureur) listent donc une pièce de plus ou de moins. Ces notes ne s'affichent que dans les listes JcE, qui n'ont pas changé.

**Notes** (`_build/corrections/notes.json`) : les notes JcJ décrivent des effets (puissance contre les humanoïdes, Fatal Wound, absorption), pas des rangs. Aucune ne contredit les nouveaux rangs. La note de l'Armes sur Arcanite Reaper et Hanna reste juste. Le build accepte toutes les notes.

**Anneaux de la réputation The Watchers.** Une autre branche (`claude/remesure-wowsims-5e3116`) fait passer ces 15 anneaux (275968 à 275984) en phase de raid : la réputation ne sera accessible qu'à la sortie des raids, prévue le 9 décembre. Aucun des 208 premiers choix ni des 529 cases ci-dessus ne dépend d'eux, car ils n'apparaissent pas avec les réglages par défaut. Avec un plafond de rang 6, 12 des 292 déplacements les concernent, tous aux doigts. Ils disparaîtront avec ce changement de phase et ne sont pas un effet durable de l'Endurance. Avec ×1,5, le poids ne dépend plus d'aucun set : ce changement de phase ne le modifie pas.

## 5. Ce qui n'a pas pu être vérifié

- **15 points de vie par point en jeu.** La source est la note de Blizzard, pas une mesure. Une lecture en jeu le confirmerait (voir les questions).
- **La valeur de l'Endurance face aux autres statistiques.** ×1,5 suppose que 10 points de vie valent autant après le patch qu'avant. Les réserves ont grossi d'environ un tiers pendant que les dégâts restaient les mêmes, donc chaque point de vie pèse un peu moins dans un duel. C'est l'écart avec l'option écartée. Rien ne mesure les combats JcJ : ni ForeverDB, ni Easy BIS, ni un simulateur.
- **Les poids d'origine de ForeverDB** restent des choix sans source publiée. Cette revue les met à l'échelle du patch sans les juger.
- **Pas vérifié en jeu** : aucune liste de cette branche n'a été chargée dans le client.

## 6. Questions pour toi

1. **Une lecture en jeu**, pour confirmer le chiffre : la vie affichée avec et sans une pièce de N d'Endurance devrait différer de 15 × N (par exemple 300 pour 20 d'Endurance).
2. **Talisman of Arathor / Defiler's Talisman** en premier bijou pour 22 spécialisations de plus : le garder, ou compter son effet à l'utilisation à part ?
3. **Paladin Protection** : l'insigne d'Alterac sort de ses bijoux affichés. Le remettre comme option situationnelle ?
4. **Les suites JcE du même correctif**, hors de cette revue et rien n'est changé :
   - Mark of Tyranny, dans les listes de bijoux JcE des tanks, est compté comme 620 de vie = 62 Endurance (`specs.tank_trinket_bonuses`, « 10 HP = 1 Stamina »). Avec 15 par point, c'est 41 Endurance : son rang baisserait.
   - Les poids JcE de l'Endurance des tanks ont la même question d'échelle, avec en plus +10 % de dégâts des ennemis dans les donjons 50+.
   - Potions de soins, bandages et nourriture rendent 25 % de plus. Le fichier de consommables de ForeverDB (`Consumables.lua`, inchangé le 2 décembre) donne encore les anciennes valeurs. L'ordre entre potions de soins ne change pas, mais les montants affichés sont périmés et les Pierres de soins, non concernées, perdent du terrain.
   - Les données ForeverDB du 2 décembre ajoutent la puissance des sorts ou les soins à 60 armes de lanceur de sorts. C'est une mise à jour de données, indépendante de l'Endurance.
