# Classements AoE / Dungeons de phase 1 · 14 décembre 2026

Les 21 profils DPS d’Easy BIS ont chacun une liste Alliance et une liste Horde. Dans **Objets → PvE → AoE / Dungeons**, choisir **Pré-raid** restitue les classements initiaux. À partir de la **phase 1**, l’addon compare les pièces pré-raid aux nouvelles récompenses. Les phases ultérieures utilisent ce dernier classement disponible. Les spécialisations de soin et de tank conservent leurs listes habituelles.

[Comparaison des 624 emplacements](aoe-phase1-comparaisons.csv) · [Diagnostic avant correction](aoe-phase1-2026-12-14.md) · [Protocole historique](../design/classement-aoe.md)

## Choix retenus

Les 42 listes changent. Sur les **624 emplacements** comparés, 381 accueillent au moins une pièce de phase 1. Dans 426 cas, le premier choix pré-raid ne fait plus partie des objectifs, y compris 14 mains gauches libérées par une arme à deux mains. Ce décompte conserve un anneau ou un bijou pré-raid s’il figure encore dans la paire, même en deuxième position.

Avant le déblocage de la deuxième pièce d’artisanat, **411 des 694 objectifs** proviennent de la phase 1, soit 83 objets distincts. Les 283 autres objectifs existaient déjà en pré-raid. Chaque liste retient entre 6 et 13 pièces de phase 1.

Le CSV donne les noms anglais et les identifiants en jeu. Les deux colonnes de phase 1 indiquent les objectifs avant et après le déblocage de la deuxième pièce d’artisanat. « Deux mains » en main gauche signifie que la configuration recommandée utilise déjà les deux mains. Le tableau présente uniquement les objectifs, sans filtre de source.

| Profil Alliance | Emplacement | Premier choix pré-raid | Objectifs de phase 1 |
|---|---|---|---|
| Chasseur Précision | Taille | Warpwood Binding | Moonsplitter Cord |
| Guerrier Fureur | Taille | Might of the Timbermaw | Warbelt of the Wildlord |
| Mage Feu | Anneaux | Don Mauricio’s Band of Domination | Don Mauricio’s Band of Domination + Warden’s Signet of Brilliance |
| Voleur Combat | Anneaux | Painweaver Band | Warden’s Signet of Ferocity + Loop of Lingering Echoes |

Le Chasseur et le Guerrier bénéficient de pièces hybrides que l’ancien filtre écartait. Pour le Mage Feu, la mesure par paire maintient l’anneau pré-raid aux côtés du nouveau. Pour le Voleur Finesse des deux factions, le déblocage de la seconde pièce d’artisanat modifie le torse, les mains et les jambes.

## Mesures

La base locale ForeverDB `2026-11-30.3b5590c2` et les corrections du dépôt décrivent les objets. Le moteur WoWSims Forever `9546fde2` utilise les rotations des profils AoE du dépôt et les préréglages locaux `9a96feab`. Le profil Survie à distance correspond à l’index 4 de l’addon. Chaque faction a sa propre race et sa tenue de référence.

- **Pack court** — 2 000 essais de 15 secondes sur quatre humanoïdes de niveau 60, avec 3 000 d’armure. Graine 4242.
- **Parcours** — 2 000 essais, d’abord quatre élites à 7 500 PV, puis une cible à 22 500 PV, puis trois élites et quatre ennemis à 2 500 PV. Le reste du groupe apporte 1 500 DPS. Les déplacements durent deux secondes, le mana revient à 100 % et les temps de recharge continuent entre les groupes. Graine 42430.
- **Score** — Pour chaque scénario, on rapporte le gain moyen de dégâts du joueur et de ses familiers à la moyenne de référence. La moyenne des deux pourcentages donne le score. Les essais sont appariés par graine. Les erreurs standard normalisées sont additionnées avec les mêmes poids pour fournir une borne prudente. Un faible écart peut relever du bruit de simulation. Le score ne prédit pas la durée réelle du donjon.

L’archive couvre 1 419 objets distincts, dont 416 des 453 pièces de phase 1 inventoriées. Les 37 autres restent hors sélection pour les profils DPS, notamment des ensembles de soin, des boucliers et des reliques. Avec six alternatives et la limite initiale d’artisanat, 261 pièces distinctes de phase 1 figurent dans les listes.

L’archive contient 9 823 comparaisons par emplacement hors armes de main, 2 214 essais supplémentaires de paires d’anneaux et de bijoux, 2 096 configurations d’armes et 1 006 tenues d’armure. Ces nombres comptent les entrées de mesure par profil et par faction. Une même paire peut être mesurée dans les deux sens.

## Arbitrages et limites

- **Sélection** — Les comparaisons reprennent les candidats des listes pré-raid et les objets de phase 1 compatibles avec le profil, le niveau et la faction. Le contrôle accepte aussi des pièces hybrides utiles, certaines reliques de classe et le critique de l’objet 278611 encodé séparément dans le moteur. Les objets JcJ et les suffixes aléatoires sont exclus. L’armure de référence reprend les premiers choix de raid compatibles, complétés par les choix AoE pré-raid.
- **Anneaux et bijoux** — Le premier passage garde le second emplacement équipé. Les quatre premiers candidats, les trois premiers déjà observés et le partenaire témoin sont ensuite croisés lorsque les règles d’équipement le permettent. L’ordre tient compte des dégâts de la paire avec un dénominateur commun. L’infobulle montre le gain individuel avec le partenaire indiqué. Les deux membres de la paire gagnante sont suivis.
- **Armes** — Chaque arme est évaluée dans une configuration compatible. Les essais incluent les anciennes paires, les partenaires d’ensemble et jusqu’à deux passages de croisements entre les cinq premières armes de chaque main. Les points d’arme utilisent 2 048 essais et la pondération historique de la rotation. Une arme à deux mains retenue supprime l’objectif de main gauche.
- **Ensembles** — Des tenues complètes testent les seuils de 2, 4, 6 ou 8 pièces disponibles et les variantes avec une ou deux pièces d’artisanat. Une tenue peut remplacer les choix individuels si son gain sur la référence sans artisanat dépasse trois fois sa borne d’erreur standard. La quête 96411 déverrouille le second emplacement d’artisanat. Avec le filtre des objets déjà observés, le classement utilise les pièces admissibles par emplacement et les paires mesurées dont les deux objets sont visibles.
- **Précision** — La recherche ne couvre pas toutes les combinaisons possibles d’une tenue. Les effets activables dépendent de la rotation et des temps de recharge. Quatre objets ont un déclenchement de dégâts sans fréquence vérifiée dans ce moteur, les identifiants 278217, 278229, 278304 et 278461. Leur contribution peut être sous-estimée. L’infobulle le signale lorsque l’un d’eux apparaît dans la configuration.

Les [mesures des quatre effets dans la nouvelle révision de WoWSims](aoe-phase1-procs.md) préparent la prochaine campagne. Les scores de cette page restent ceux de la révision `9546fde2`.

## Reproduire les contrôles

Depuis le dossier EasyBIS avec Python et Lupa, la génération ordinaire relit l’[archive de phase 1](../../_build/corrections/aoe_phase1.json) et vérifie les profils, les objets, les mesures et les partenaires. Elle fonctionne sans relancer WoWSims.

```powershell
python -I _build/build.py
python -P -m unittest discover -s _build/tests -p "test_aoe*.py"
```

Les tests natifs du pré-raid nécessitent en plus les variables `EASYBIS_WOWSIMS`, `EASYBIS_PACK_CLI` et `EASYBIS_ROUTE_CLI`. Elles doivent pointer vers l’arbre historique `07648faf` et les deux exécutables `wowsimcli` compilés avec les scénarios correspondants.

Pour recalculer les mesures de phase 1 sous Windows, préparer Go, ForeverDB et les deux arbres WoWSims dans `_build/cache` sous les noms `ForeverDB`, `ws9546` et `wowsims-src-9a96feab`. Le simulateur lit les listes locales de raid et de pré-raid. Les résultats intermédiaires et le fichier `comparaisons.csv` sont conservés dans `_build/cache/aoe-phase1-1214`.

```powershell
$env:GOMAXPROCS = "12"
$env:GOAMD64 = "v2"
python -P _build/simulate_aoe_phase1.py build
python -P _build/simulate_aoe_phase1.py smoke
python -P _build/simulate_aoe_phase1.py complete
python -P _build/simulate_aoe_phase1.py export
python -I _build/build.py
python -P _build/aoe_phase1_audit.py --compare
```
