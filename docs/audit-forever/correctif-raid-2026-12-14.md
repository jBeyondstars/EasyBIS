# Plan de correction des listes de phase 1 · 14 décembre 2026

> **Suivi du 15 décembre** — Le [bilan des calculs](correctif-raid-2026-12-15.md) tient compte de l’article révisé à 376 identifiants. Le relevé du 14 ci-dessous conserve le périmètre initial.

**Recalculer les 162 listes PvE, AoE et JcJ de phase 1 sur les deux factions.** Chacune comporte au moins un premier choix modifié. La première étape est de valider les valeurs utilisées par le générateur et par WoWSims. Les chiffres ci-dessous mesurent l’exposition des listes de la version 1.13.8. Ils ne prédisent pas combien de BiS changeront.

[Inventaire des 375 objets](correctif-raid-2026-12-14-objets.csv) · [Emplacements et objets à revoir par profil](correctif-raid-2026-12-14-profils.csv)

## Ce qui a changé

[Kaivax a confirmé le déploiement](https://us.forums.blizzard.com/en/wow/t/wow-forever-raid-items-update-incoming/2447823/389) le 14 décembre à 22 h 12, heure de Paris. Le [comparatif Wowhead](https://www.wowhead.com/forever/news/over-350-items-buffed-from-onyxia-barrow-deeps-hyjal-summit-in-wow-forever-384226), mis à jour à 22 h 19, donne 375 identifiants distincts. Il complète le [contrôle du matin](raids-2026-12-10.md).

- **303 hausses de niveau d’objet** depuis le niveau 65, dont 92 vers 68, 150 vers 70 et 61 vers 72. Les 72 autres fiches changent sans hausse de niveau indiquée.
- **352 fiches** ont un changement de caractéristique ou de dégâts. Pour 23 autres, Wowhead ne signale que le niveau et éventuellement le prix. Ces 23 fiches comprennent 18 jetons et 5 équipements dont il faut vérifier les effets.
- **190 objets** perdent au moins une caractéristique. Par exemple, la régénération de mana de Shard of the Scale (17064) passe de 10 à 8 malgré le gain de trois niveaux. Le toucher change sur 66 objets et l’expertise sur 22.
- **41 armes** gagnent des dégâts. Cinq changent aussi de vitesse, les objets 278202, 278217, 278478, 278661 et 278669. Trois des 41 armes sont absentes du catalogue livré (278223, 278478 et 278540).

## Périmètre mesuré dans EasyBIS

| Liste | Profils touchés | Emplacements avec un premier choix touché | Objets distincts en premier choix | Objets distincts affichés, alternatives comprises |
|---|---:|---:|---:|---:|
| PvE raid | 60 / 60 | 413 | 93 | 252 |
| AoE / donjons | 42 / 42 | 335 | 69 | 182 |
| JcJ | 60 / 60 | 338 | 63 | 240 |

Au total, **147 objets distincts** sont premiers dans au moins une liste et **278** sont affichés. Un même objet peut apparaître dans plusieurs modes. En PvE, le voleur Combat et le chasseur Survie à distance ont chacun dix emplacements touchés en tête de liste par faction. En AoE, le voleur Finesse en a douze. En JcJ, le chaman Amélioration en a neuf.

Le relevé utilise les fichiers Lua de la version 1.13.8 (`660f857`) chargés hors jeu par [Game](../../_build/tests/test_addon.py), puis [Rows.Items et Rows.Aoe](../../UI/Rows.lua). Un profil désigne une spécialisation ou variante dans une faction pour un mode donné. Le test active « Disponible maintenant » en Europe, avec un plafond de rang 11, six alternatives, une pièce d’artisan et les autres options par défaut. Les premiers choix correspondent aux lignes marquées `bis`, ex æquo de raid et options de soins compris. Deux anneaux touchés ne comptent qu’un emplacement par profil. **Aucune ligne affichée** en pré-raid ni dans les deux profils Weave de phase 1 ne correspond aux 375 ID dans cette configuration.

Dans les CSV, les colonnes « affichés » incluent les premiers choix. Les variations sont en points bruts, sans conversion en pourcentages. Un champ vide signifie que l’article n’indique aucun changement pour ce champ. Les niveaux, plages de dégâts et vitesses renseignés sont les valeurs après correctif. Les emplacements et noms des équipements proviennent de la base locale WoWSims. Les sources reprennent le catalogue EasyBIS. Utiliser les ID pour les rapprochements, en particulier pour les homonymes Spiritcaller.

## Ordre de travail

### 1. Valider les données avant toute mesure

Le [manifeste ForeverDB](https://foreverdb.net/downloads/addon-manifest.json) a changé depuis le matin, de `2026-12-14.f40d223a` à `2026-12-14.a10f1a57`. Les 353 entrées communes à l’article et aux tables `ns.gear` des deux exports sont identiques entre les exports. Les 22 autres ID sont absents des deux tables. Les [infobulles Wowhead Forever](https://nether.wowhead.com/tooltip/item/278217?dataEnv=16&locale=0) consultées pour les quatre témoins ci-dessous donnaient encore les anciennes valeurs. Les bases locales WoWSims `ws9546` et `b493565` conservent les 41 anciennes plages de dégâts et les cinq anciennes vitesses.

| Témoin | Avant | Valeur à retrouver | Contrôle associé |
|---|---|---|---|
| Eskhandar’s Collar · 18205 | 14 endurance, 12 esquive | 12 endurance, 0 esquive, 22 PA | Retirer la statistique disparue, conserver le critique |
| Rotcleaver · 278217 | 167–251 à 3,4 s | 198–298 à 3,7 s | Vérifier dégâts par coup et vitesse indépendamment de l’effet déclenché |
| Matron’s Call · 278551 | 176 soins, 58 dégâts des sorts | 184 soins, 61 dégâts des sorts | Distinguer les deux composantes et vérifier les deux configurations des soigneurs |
| Warbelt of the Wildlord · 279497 | 12 agilité, 8 intelligence, 0 toucher | 0 agilité, 12 intelligence, 8 toucher | Revoir les seuils de toucher et les ex æquo du guerrier Fureur |

1. Conserver la référence 1.13.8 et archiver les valeurs avant/après par ID avec leur provenance. Comparer les nouvelles données du client ou d’un export actualisé au relevé Wowhead. Signaler les écarts par champ. Pour les essais anticipés, isoler les valeurs provisoires dans une copie de travail.
2. Vérifier la priorité des valeurs dans [raid_launch.py](../../_build/raid_launch.py), [raid_tier_quests.py](../../_build/raid_tier_quests.py) et [raid_sim_items.py](../../_build/raid_sim_items.py). Une date d’export plus récente ne garantit pas la mise à jour des statistiques. Comparer les **valeurs finales** du générateur et du simulateur, y compris les suppressions, les résistances, les dégâts et les vitesses. Éviter de réappliquer un écart déjà intégré.
3. Séparer le changement de moteur du changement d’équipement. Conserver les essais `phase1_next` en cours comme référence distincte. Identifier les nouvelles mesures par version du moteur, données d’objets et tenue. Invalider les résultats dont un candidat, un partenaire ou une pièce de référence a changé.

**Critère de passage** — Les quatre témoins concordent et chaque champ utilisé dans les classements a été vérifié ou identifié comme provisoire. Aucune mesure fondée sur une valeur incertaine ne reçoit le statut de BiS confirmé.

### 2. Réconcilier le catalogue et les sources

| Groupe | ID | Action |
|---|---:|---|
| Équipements du catalogue de raid | 218 | Actualiser 160 pièces d’Hyjal, 42 de Barrow et 16 d’Onyxia selon les attributions locales |
| Jetons déjà référencés | 12 | Contrôler les liens vers les quêtes, sans classer le jeton comme équipement |
| Récompenses T1 déjà référencées | 68 | Recalculer les ensembles avec les quatre autres récompenses existantes conservées comme concurrentes |
| Autres objets présents | 5 | Vérifier Quel’Serrar (18348) et les quatre fabrications Spiritcaller (273932–273935) |
| ID absents de Data/Items.lua | 72 | Vérifier six jetons de gants ou jambes, 36 pièces T1 correspondantes et 30 autres objets |

Ces groupes sont exclusifs. Les 72 absences du catalogue et les 72 fiches sans hausse de niveau sont deux ensembles différents. Pour chaque objet absent, consigner la source, la phase, les restrictions de classe et la preuve d’obtention avant de le rendre disponible. Conserver à part les objets sans provenance confirmée. Pour les gants et jambes, vérifier toute la chaîne boss → jeton → quête → pièce et étendre les emplacements pris en charge si elle est confirmée.

### 3. Recalculer les listes

1. **Armes et ensembles.** Revoir d’abord les 38 armes déjà référencées et toute nouvelle arme validée. Comparer les paires de mains, les armes à deux mains et les armes à distance avec enchantements. Crystalstring Hornbow (278666) figure en tête de 41 profils. Refaire les combinaisons d’anneaux, bijoux, bonus T1 et limites d’artisan. Réexaminer aussi les candidats hors des six alternatives.
2. **PvE raid.** Reconstituer chaque tenue après les changements de toucher, d’expertise et de bonus d’ensemble. Relancer les comparaisons DPS sur le boss neutre de niveau 63 pendant 180 s. Réévaluer les effets conditionnels à part et réappliquer le [protocole des ex æquo](phase1-dps-ex-aequo.md). Pour les tanks, contrôler survie et menace. Pour les soigneurs, distinguer puissance de soins et régénération avec les pondérations de chaque spécialisation.
3. **AoE / donjons.** Rejouer les [deux scénarios](aoe-phase1-classements.md) pour les 42 profils avec les nouvelles tenues de référence. Isoler les effets de Rotcleaver, Secare’alas et Soulrip Staff. Conserver Prism of Duality (278304) comme contrôle du moteur, son ID est absent de l’article.
4. **JcJ.** Recalculer les pondérations et les arbitrages entre endurance, dégâts et soins pour les 60 profils, avec et sans plafond de rang. Vérifier en priorité les pièces qui perdent de l’endurance, dont Spritewing Mantle (278263), qui passe de 25 à 11.

### 4. Vérifier avant publication

- Régénérer les données avec les scripts du dépôt. Comparer avant/après par mode, faction, spécialisation et emplacement, y compris les alternatives, ex æquo, notes, statuts estimés et raisons des changements indirects.
- Contrôler les deux limites d’artisan, les sources observées, les restrictions de faction, la disponibilité, les deux phases et l’affichage avec ou sans alternatives. Justifier tout changement en pré-raid ou en Weave.
- Exécuter les tests du générateur et de l’addon, puis vérifier en français et en anglais les listes, infobulles et objectifs Donjons/Raids. Tester les deux configurations d’armes des soigneurs et la suppression de l’objectif de main gauche si une arme à deux mains gagne.
- Publier le bilan des premiers choix remplacés, conservés, ex æquo ou encore estimés, et le relevé des objets restant sans source. Le présent audit ne modifie aucun classement.
