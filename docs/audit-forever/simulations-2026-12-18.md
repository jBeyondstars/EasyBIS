# Simulations du 18 décembre 2026

**35 des 42 tenues DPS de raid changent** sans récompenses JcJ. Les gains vont de 4,03 à 46,18 DPS face aux tenues précédentes rejouées avec le même moteur. Les sept autres gardent leur équipement. Les essais de soins, de tank et de donjon sont fournis séparément. Ils ne remplacent pas les recommandations de ces modes.

- [Comparaison avec la tenue précédente, par spécialisation et faction](simulations-2026-12-18.csv)
- [Décisions par rang JcJ et plafond d’artisanat](t1-raid-dps-2026-12-16.csv) · gains par rapport à la liste standard du jeu de données
- [Archive des essais et des sélections](simulations-2026-12-18.zip) · `comparaisons.csv` rassemble les mesures de confirmation par rôle. Les lignes de référence sont incluses.

## Prêtre Ombre

**King’s Covenant** (278495) remplace le pendentif d’Onyxia au rang 1 avec **Warden’s Signet of Brilliance** (275982) et **Signet of Darkhallow** (278981). Résultat identique avec les récompenses JcJ activées. En pré-raid, *Nacreous Shell Necklace* reste premier.

| Collier seul sur la tenue finale | Alliance, DPS | Horde, DPS |
|---|---:|---:|
| King’s Covenant | 1 019,91 | 1 022,95 |
| Onyxia Tooth Pendant | 1 010,73 | 1 013,82 |
| Nacreous Shell Necklace | 1 009,07 | 1 012,12 |

Sur l’ancienne référence standard, Onyxia battait Nacreous d’environ 1,5 DPS. King’s Covenant figurait encore dans les alternatives estimées. Avec les nouvelles bagues et le reste de la tenue fixé, son avantage sur Onyxia est de **9,18 DPS** côté Alliance et **9,14 DPS** côté Horde (erreurs types de 0,08 et 0,10). Le gain de la tenue complète par rapport à l’ancien choix est de **36,05 et 28,99 DPS** respectivement.

Par faction, 12 colliers et 9 bagues donnent 424 combinaisons admissibles après exclusion des récompenses incompatibles de la tête d’Onyxia. La sélection passe de 256 à 2 000 combats, puis à 8 000 pour chacun des 11 finalistes. Les fichiers `PRIEST-3-*-ring.json` donnent les comparaisons finales. Les duels exploratoires sur l’ancien équipement sont dans `necks.json`.

## Autres résultats

- **Guerrier** · En Armes, sur 8 000 combats, les *Bearclaw Bracers* gagnent 3,53 et 3,92 DPS face aux *Bracers of Royal Authority*, à tenue identique. Les *Nightwarden Bindings* perdent 4,90 et 4,56 DPS. En Fureur côté Alliance, la combinaison *Bearclaw Bracers*, *Locket of Forbidden Love* et *Band of Fallen Ambition* gagne 19,40 DPS sur la tenue précédente. Les essais figurent dans `wrist.json`, `pending/` et `recheck/`.
- **Mage Givre** · Sur la nouvelle tenue, *Parallax* et *Inverted Stopwatch* apportent ensemble 9,19 DPS côté Alliance et 10,08 côté Horde. Le gain total atteint respectivement 37,51 et 46,18 DPS. En Démonologie, *Parallax* perd 7,08 et 6,96 DPS face à l’arme de la tenue retenue.
- **Chasseur Précision, Alliance** · Après 48 000 combats, la tenue avec *Inverted Stopwatch* gagne 4,03 DPS sans récompenses JcJ. Avec ces récompenses, son avance de 0,68 DPS est traitée comme une égalité pratique. La même tenue sans pièce JcJ est retenue.
- **Druide Félin** · Sur 12 000 combats par option, *Idol of Primal Attraction* est à −0,80 et −0,40 DPS face à *Idol of the Dream* (erreurs types de 0,31 et 0,30). Le résultat ne justifie pas de remplacer l’idole actuelle. Le [modèle de Griffure](https://github.com/wowsims/forever/blob/c0ee17347e9801734a189a84707452f70bae1349/sim/druid/item_idols.go#L153-L173) comporte encore une hypothèse sur le dernier tick. Le bonus contre les démons est hors scénario.
- **Prêtre soigneur** · Le contrôle des ensembles du 17 distingue bâton avec bonus aux soins et arme à une main avec Insight. En soins soutenus, les meilleurs résultats mesurés sont à cinq pièces de Conviction sans casque en Discipline et sans bottes en Sacré. En Sacré avec deux soins, quatre pièces de Conviction et trois de Vertueux arrivent en tête, avec le bâton 266151 pour la variante à deux mains. Les 12 contrôles et les écarts sont dans `priest/`.
- **Autres rôles** · Le paladin Protection réduit les dégâts reçus de 17,31 et 17,20 par seconde avec la variante `2/0/1` face à sa référence, sans perte de menace. En Restauration, les meilleurs essais du druide combinent quatre pièces de palier et quatre de donjon. Le chaman gagne environ 5,2 soins effectifs par seconde avec *Chaps of Faded Reverie*. Ces comparaisons ciblées ne couvrent pas toutes les combinaisons de ces rôles.

## Méthode et limites

[WoWSims Forever c0ee1734](https://github.com/wowsims/forever/commit/c0ee17347e9801734a189a84707452f70bae1349) est compilé avec les malus d’endurance de *Sonya’s Darkened Glaive* (−11) et d’esprit de *Felbrand* (−10), ainsi que les caractéristiques de *Deepburn Mantle*, absente de la base. Les 18 casques T1, quatre robes et quatre chevalières exaltées des Watchers ont déjà leurs valeurs corrigées dans cette révision et lors de la campagne DPS du 17. Les 38 nouveaux équipements et le bâton de Nythus figurent dans les essais. L’effet arcanique de *Riftbite* manque toujours dans le moteur. Son résultat partiel ne sert pas à la promouvoir. Le retour de vie de *Bark of the Scale* exige la mort d’un draconien.

En raid DPS, le boss neutre de niveau 63 reste immobile sur sol sec pendant 180 secondes. Les essais utilisent les mêmes graines par comparaison. Le premier passage WoWSims comporte 8 032 configurations à 192 itérations, puis 2 229 à 2 000, références incluses. Les 42 profils de donjon évaluent à la fois un groupe court et un parcours. Pour les quatre profils de Restauration, le moteur Swing Timer complète WoWSims avec 300 configurations à 256 itérations puis 42 à 2 000, sur 120 secondes en raid de 20.

Les variantes d’armure et de bagues sont recombinées autour des tenues retenues, avec contrôle du retrait de chaque changement. Les armes et bijoux prometteurs sont rejoués dans ce contexte. Les duels finaux utilisent 4 000 itérations, 8 000 en Ombre et 48 000 pour le cas serré du chasseur. Les changements doivent conserver un avantage lorsque les fréquences de déclenchement incertaines sont divisées par deux. Les gains d’équipement ne s’additionnent pas. Les essais ciblent les nouveautés et les choix précédents, sans recherche exhaustive de toutes les permutations.

Dans l’archive, `plan.json` relie les configurations aux résultats de `screen/` et `review/`. Les comparaisons de tenues se trouvent dans `joint/`, `extra/` et `recheck/`. Les 42 fichiers de `published/` alimentent les cartes de l’addon. Le générateur les réutilise si les empreintes des 42 entrées précédentes correspondent à `manifest.json`. Une nouvelle campagne utilise ses propres résultats.
