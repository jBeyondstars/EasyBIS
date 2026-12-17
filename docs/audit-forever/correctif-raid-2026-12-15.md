# Correctif de phase 1 · résultats du 15 décembre 2026

**Les 162 listes ont fait l’objet d’une première comparaison.** Les essais identifient 58 tenues DPS à retenir pour la revue et 373 changements d’emplacement dans les listes recalculées par le générateur. Ces deux nombres mesurent des choses différentes. Ce bilan historique précède l’intégration des deux listes PvE du prêtre soigneur et la [comparaison des armures pour toutes les spécialisations](t1-classes-2026-12-15.md). Les autres propositions restent à valider.

| Travail | Profils examinés | Résultat | Détail |
|---|---:|---|---|
| Raid DPS | 42 | 28 tenues gagnent face à la référence | [Duels](correctif-raid-2026-12-15-duels.csv) |
| AoE et donjons | 42 | 30 tenues gagnent en moyenne sur deux scénarios | [Duels](correctif-raid-2026-12-15-duels.csv) |
| Soins | 10 | 28 emplacements changent sur 8 profils | [Pondérations](correctif-raid-2026-12-15-ponderations.csv) |
| Tanks | 6 | 24 emplacements changent sur 6 profils | [Pondérations](correctif-raid-2026-12-15-ponderations.csv) |
| Chasseur Survie mêlée | 2 | 6 emplacements changent sur 2 profils | [Pondérations](correctif-raid-2026-12-15-ponderations.csv) |
| JcJ | 60 | 315 emplacements changent sur 60 profils, plus 4 inversions d’ordre | [Pondérations](correctif-raid-2026-12-15-ponderations.csv) |

Une liste correspond à une spécialisation ou variante, une faction et un mode. Une bague remplacée dans une paire compte pour un emplacement. La référence de départ est Easy BIS 1.13.8. L’ajout de Twisted Bough of the World Tree (266151) dans le catalogue du 15 est distinct de ces travaux. Le bâton ne figure dans aucun des remplacements proposés.

**Complément sur les ensembles de soins.** Le [comparatif T1 et Vertueux](t1-soins-2026-12-15.md) isole les bonus de tenue absents de la première comparaison pondérée. Le prêtre dispose désormais du classement pondéré à quatre pièces et du sélecteur de tenues selon la rotation et les armes. Le premier CSV de pondérations conserve la référence antérieure à cette intégration. Relancer la comparaison sur la version installée mesure les écarts restants.

## Changements à revoir en premier

- **Guerrier Armes en donjon.** La tenue Alliance avec Eskhandar’s Collar, Vest of the Lightless Sky et Rotcleaver gagne 7,83 % en moyenne. La tenue Horde avec Eskhandar’s Pelt et Rotcleaver gagne 5,55 %. Ce sont des gains de tenues complètes. On ne peut pas les attribuer à la hache seule.
- **Druide Équilibre en raid.** Gloves of Unbound Thought, Miststalker Leggings et Soulrip Staff gagnent ensemble 21,17 DPS côté Alliance et 21,58 côté Horde. Vérifier la sensibilité à la fréquence de déclenchement du bâton.
- **Druide Équilibre Horde en donjon.** Le gain moyen de 2,74 % masque un écart entre les deux scénarios, +5,63 % sur le groupe et −0,15 % sur le parcours. La proposition dépend du type de combat.
- **Soins et survie.** Spritewing Mantle (278263) atteint 31 soins et 10 dégâts des sorts, mais perd 14 endurance. Greathelm of the Colossus (278258) gagne 23 endurance et perd ses 230 points d’armure bonus. Comparer les rôles séparément.

## Rapprochement des sources

L’[article Wowhead révisé](https://www.wowhead.com/forever/news/over-350-items-buffed-from-onyxia-barrow-deeps-hyjal-summit-in-wow-forever-384226) contient désormais **376 ID**, dont Gharalis’ Nightmare (278504). La version précédente du [plan du 14 décembre](correctif-raid-2026-12-14.md) et ses deux CSV restent le relevé historique des 375 ID. La révision décrit 37 variations de bonus conditionnels sur 36 objets. Les 303 hausses de niveau concordent avec les données du [client 1.60.1.71427](https://storage.googleapis.com/raidbots-static/wow/forever/enUS/DBCache.bin).

Le [contrôle de 380 ID](correctif-raid-2026-12-15-controle.csv) réunit les 376 ID et quatre vérifications complémentaires. Deux équipements déjà classés, Wildstalker’s Spaulders (273902) et Amalgamation Splitter (280207), ont été ajoutés aux calculs après comparaison avec le client et [WoWSims 35c4570](https://github.com/wowsims/forever/blob/35c457067d324d6dc2e32482d17789246b9835c9/assets/database/db.json). Bracers of the Unmade King (280208) reste sans source confirmée et Black Court Bindings (279047) sans écart comparable.

| État | ID |
|---|---:|
| Équipements du catalogue examinés, dont deux changements de niveau seuls | 294 |
| Jetons déjà référencés | 12 |
| Jetons de gants ou jambes et récompenses T1 en attente | 6 + 36 |
| Autres objets sans attribution confirmée | 31 |
| Fiche sans écart comparable | 1 |

La colonne « Boss à confirmer » indique des pistes issues du [suivi des butins](raids-2026-12-10.md). Aucun objet sans source n’a été rendu disponible. Les 294 entrées [avant et après le correctif](../../_build/corrections/raid_fix_20261215.json) conservent les statistiques de classe, les caractéristiques supprimées dans la référence et les valeurs finales dans la variante. Une seconde application est sans effet. Une valeur locale inattendue arrête l’application avant la première écriture.

## Méthode et limites

**Raid et AoE.** Le moteur local [b493565](https://github.com/wowsims/forever/tree/b493565a7fd2627997bb742643b360eb11ef4d6d) reçoit les valeurs d’équipement de 35c4570, les vitesses et la nouvelle base de dégâts de Storm Shot. Cette expérience isole les changements d’objets en conservant les règles de classe et les taux de déclenchement de b493565. Les tenues initiales et candidates utilisent toutes deux les nouvelles statistiques. Les écarts mesurent le bénéfice d’un changement de tenue après le correctif.

1. Un premier passage à 128 essais compare 1 037 variantes en raid et 2 320 en AoE aux références. La recherche porte sur une sélection d’alternatives, de paires et d’armes. Les 26 profils sans finaliste restent à examiner.
2. Les meilleurs changements par groupe et leurs combinaisons compatibles sont rejoués à 2 000 essais avec une autre graine. Cela représente 83 variantes en raid et 81 en AoE.
3. Un duel indépendant à 8 000 essais par tenue vérifie chacun des 58 finalistes. Le gain doit dépasser quatre erreurs standard et 1 DPS en raid ou 0,10 % en AoE aux deux derniers passages. Le raid utilise un boss neutre pendant 180 secondes. L’AoE utilise la moyenne des gains relatifs du groupe et du parcours avec activation automatique. L’erreur affichée pour l’AoE est une borne prudente obtenue par la moyenne des erreurs standard.

**Générateur.** Les 78 profils restants ont été comparés sur 15 emplacements dans les deux phases, avec le plafond européen de rang 11, une pièce d’artisan et les filtres de disponibilité. Les 1 170 premiers choix pré-raid comparés sont identiques. Les résultats candidats concordent en français et en anglais. Le générateur conserve certaines décisions issues de mesures antérieures. Le chasseur Survie mêlée reste distinct de la variante à distance utilisée en simulation. Les projections des soigneurs et des tanks exigent une revue métier avant intégration.

## Suite de l’intégration

1. **Données et effets.** Contrôler les bonus ciblés absents de la table native pour les ID 278614, 278668, 278961, 278659 et 291869. Ils restent séparés du score sur cible neutre. Revoir les effets 17068, 18348 et 278661 sur le moteur actualisé.
2. **Listes.** Élargir la recherche aux candidats hors affichage et aux seuils T1. Pour les tanks, arbitrer menace et survie. Pour les soins, valider les configurations puissance et régénération. Rejouer les paires de bijoux à activation explicite et les hypothèses basses de déclenchement. Réexaminer les ex æquo sur chaque tenue finale.
3. **Livraison.** Renouveler les archives de simulation liées aux anciennes caractéristiques avant la génération définitive. Vérifier les deux limites d’artisan, les filtres de source, les plafonds de rang, les deux factions, les notes et les objectifs en jeu. Aucun badge BiS confirmé n’est attribué par ces scripts.

## Reproduire les calculs dans cet espace de travail

Depuis la racine d’EasyBIS, utiliser les caches de campagne locaux. Les programmes de simulation nécessitent les sources b493565, les préréglages et le plan de raid de décembre, Go et la copie vérifiée de `db.json` dans `_build/cache/raid-fix-1215`. Le contrôle du client utilise l’extraction du 15 décembre dans `_build/cache/raid-watch-20261215`. La comparaison pondérée peut être rejouée avec le fichier de corrections enregistré et le cache ForeverDB du dépôt.

```powershell
python -X utf8 _build/tests/test_raid_fix_20261215.py
python -X utf8 _build/raid_fix_stats.py
python -X utf8 _build/raid_fix_engine.py
python -X utf8 _build/raid_fix_trials.py both
python -X utf8 _build/raid_fix_report.py
python -X utf8 _build/raid_fix_lists.py
```

Les résultats intermédiaires restent dans `_build/cache/raid-fix-1215`. Les fichiers Lua de ce dossier servent à la comparaison des listes pondérées. Ils ne constituent pas une version installable.
