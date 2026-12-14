# Quatre effets de phase 1 en AoE et en donjon · 14 décembre 2026

**Décision proposée** — Utiliser WoWSims Forever [b493565](https://github.com/wowsims/forever/commit/b493565a7fd2627997bb742643b360eb11ef4d6d) pour la prochaine campagne. Les quatre effets fonctionnent dans cette révision. La [campagne installée](aoe-phase1-classements.md) reste sur `9546fde2`, où ces effets sont désactivés. Aucune valeur de classement n’a été remplacée lors de cette étude.

## Fréquences à utiliser

Les PPM sont un paramètre qui fixe la probabilité par occasion admissible. Le nombre de déclenchements par minute de combat varie avec la rotation, les cibles, les échecs et les temps de recharge. Les valeurs proviennent des analyses de journaux publics de la version 1.60.1.71346, du 9 au 12 décembre. Blizzard ne fournit pas ici de taux serveur vérifié.

| Objet et identifiant | Réglage WoWSims | Observations publiées | Confiance |
|---|---:|---|---|
| Wyr’raendor, the Rotcleaver · 278217 | **2,0 PPM** | 9 570 déclenchements pour 84 401 coups admissibles, 69 porteurs. Estimation 2,00, intervalle à 95 % de 1,97 à 2,03 | Bien étayé |
| Secare’alas · 278461 | **3,1 PPM** | 171 pour 2 079 coups, soit 3,08 PPM. Une seule sortie d’un seul voleur | Provisoire, surtout en main droite |
| Soulrip Staff · 278229 | **2,1 PPM** | 2 369 pour 43 927 occasions, 39 porteurs. Estimation 2,095, intervalle de 2,02 à 2,18 | Estimation sur journaux |
| Prism of Duality · 278304 | **2,8 PPM** | 2 709 pour 37 122 occasions, 22 porteurs. Estimation 2,825, intervalle de 2,74 à 2,93 | Estimation sur journaux |

Pour les armes, voir [EV-0293](https://github.com/wowsims/forever/blob/b493565a7fd2627997bb742643b360eb11ef4d6d/docs/evidence/EV-0293-proc-rates-of-the-raid-weapons-of-build-71346.md) et la [modification du 12 décembre](https://github.com/wowsims/forever/pull/1536). Le [relevé local antérieur](phase1-dps-ex-aequo.md) comptait 171 déclenchements sur 2 083 coups en main gauche. Compte tenu du chevauchement possible, ces résultats ne sont pas additionnés.

Pour les lanceurs de sorts, voir [EV-0297](https://github.com/wowsims/forever/blob/b493565a7fd2627997bb742643b360eb11ef4d6d/docs/evidence/EV-0297-soulrip-staff-and-prism-of-duality-procs.md) et la [discussion du 13 décembre](https://github.com/wowsims/forever/pull/1548). Le [tableau récapitulatif](https://github.com/wowsims/forever/issues/964) indique encore les premières estimations de 1,9 et 2,55 PPM. La revue a élargi l’échantillon, puis [le code fusionné](https://github.com/wowsims/forever/commit/15c72bc) a retenu 2,1 et 2,8. Les analyses de coups isolés donnent respectivement 1,96 et 2,72 PPM. Les deux méthodes reposent en partie sur les mêmes combats et les projectiles compliquent l’attribution des impacts. Si un classement est serré, comparer ces hypothèses basses aux réglages retenus.

## Ce que le simulateur doit faire

### Coups d’arme

La probabilité de base vaut `PPM × vitesse de base de l’arme / 60` par coup admissible de la main concernée. Laisser le moteur filtrer les techniques, la main et les changements de forme.

- **Rotcleaver** — 3,4 s donnent 11,33 % par coup. Le sort 1306622 inflige des dégâts de Nature à la cible et peut toucher un second ennemi. Un seul déclenchement peut donc produire deux impacts. Les journaux comptent 13 730 événements de dégâts pour 9 570 déclenchements. Dégâts triplés sur les plantes et les morts-vivants.
- **Secare’alas** — 1,6 s donnent 8,27 % par coup. Skyshatter 1307696 inflige des dégâts de Nature. Le moteur applique le multiplicateur ×3 aux draconiens. Le cas général des ennemis ailés reste incomplet dans les [définitions de famille](https://github.com/wowsims/forever/blob/b493565a7fd2627997bb742643b360eb11ef4d6d/tools/database/overrides/spell_overrides.go#L386-L393). Ne pas attribuer ce bonus aux humanoïdes standards.

Les [déclarations des armes](https://github.com/wowsims/forever/blob/b493565a7fd2627997bb742643b360eb11ef4d6d/sim/common/forever/stat_bonus_procs_auto_gen.go#L4532-L4563) sont déjà actives. Ajouter un effet externe ferait compter les dégâts deux fois.

### Sorts offensifs

Pour un impact admissible, la probabilité standard vaut `PPM × max(temps d’incantation en secondes, 1,5) / 60`. Un instantané donne donc **5,25 %** pour Soulrip et **7 %** pour le Prisme. À 2,5 s, ces probabilités passent à 8,75 % et 11,67 %. Le moteur traite chaque cible touchée et respecte le délai interne commun à l’effet. Les dégâts périodiques successifs, les coups de baguette et les sorts ratés n’ouvrent pas de nouveaux jets. La prise en compte exacte de la hâte côté serveur reste à confirmer. Voir [le calcul dans WoWSims](https://github.com/wowsims/forever/blob/b493565a7fd2627997bb742643b360eb11ef4d6d/sim/common/forever/items_weapons.go#L1070-L1129).

- **Soulrip** — Déclencheur 1307315, projectile d’Ombre 1307288, délai interne de 1 s. Les dégâts sont triplés sur les morts-vivants. Le transfert de 98 mana nécessite une cible qui en possède. Les cibles des scénarios n’en ont pas et [le moteur ne simule pas ce transfert](https://github.com/wowsims/forever/blob/b493565a7fd2627997bb742643b360eb11ef4d6d/sim/common/forever/items_weapons.go#L431-L460).
- **Prisme** — Déclencheur 1308128, délai interne de 100 ms. Tirer une seule école à parts égales, Nature 1308131 avec trajet ou Arcanes 1308132 instantané. Le bonus ×3 vise les elfes, y compris les elfes morts-vivants. L’application initiale d’un sort de dégâts périodiques peut déclencher l’effet. Un affaiblissement sans dégâts en est exclu. [Le cas de Bane of Doom reste incertain](https://github.com/wowsims/forever/blob/b493565a7fd2627997bb742643b360eb11ef4d6d/sim/common/forever/items_trinkets.go#L312-L352).

**Exception des canalisations de zone.** Sur Blizzard et Pluie de feu, Soulrip dispose d’un jet par ennemi à l’ouverture, sur une base de 1 s, soit **3,5 %** avant le délai interne. Le Prisme n’en a aucun. Les journaux d’EV-0297 attestent 23 déclenchements de Soulrip sur 537 cibles de ces deux sorts. Le Prisme en compte zéro sur 1 009 cibles de canalisations de zone. Flammes infernales ne déclenche aucun des deux effets.

## Essais avec les profils Easy BIS

[Résultats détaillés par faction, effet et vague](aoe-phase1-procs.csv) · [Script de vérification](../../_build/aoe_proc_research.py)

Les chiffres ci-dessous représentent les **dégâts moyens du seul effet** sur le pack de 15 secondes et sur le parcours entier. Ils ne mesurent ni un gain de DPS sur le concurrent, ni une amélioration nette de l’équipement. Les deux écoles du Prisme sont additionnées.

| Profil et objet | Pack Alliance | Pack Horde | Parcours Alliance | Parcours Horde |
|---|---:|---:|---:|---:|
| Guerrier Armes · Rotcleaver | 454 | 449 | 973 | 969 |
| Paladin Vindicte · Rotcleaver | 398 | 387 | 858 | 862 |
| Voleur Assassinat · Secare’alas en main droite | 89 | 89 | 207 | 204 |
| Voleur Assassinat · Secare’alas en main gauche | 76 | 75 | 215 | 213 |
| Mage Givre · Soulrip | 83 | 83 | 129 | 130 |
| Prêtre Ombre · Soulrip | 53 | 55 | 144 | 140 |
| Mage Feu · Prisme | 626 | 657 | 893 | 915 |
| Mage Givre · Prisme | 141 | 162 | 196 | 207 |
| Prêtre Ombre · Prisme | 88 | 89 | 249 | 242 |
| Démoniste Affliction · Soulrip | 0 | 0 | 30 | 31 |
| Démoniste Affliction · Prisme | 0 | 0 | 51 | 50 |
| Chasseur Précision · Prisme ou Secare’alas | 0 | 0 | 0 | 0 |

Pour le Démoniste Affliction, seule la vague centrale monocible produit des dégâts de ces deux effets. Les contrôles limités à Blizzard ou à Pluie de feu donnent environ 27 dégâts de Soulrip par pack et zéro pour le Prisme. Le Guerrier Armes ne déclenche pas non plus le Prisme avec sa rotation testée. Un résultat nul sur un profil ne prouve pas une exclusion de toute sa classe.

## Intégration recommandée

1. Conserver l’archive précédente, épingler le nouveau moteur dans la génération et le contrôle de l’archive, puis recompiler le pack, le parcours et le calcul des points d’arme. Employer un répertoire de résultats propre. Désactiver les anciens ajouts expérimentaux pour ces quatre effets.
2. Relancer les 42 listes. Le Prisme est candidat dans les 42, même si les alternatives affichées n’en montrent qu’une partie. Refaire les croisements de bijoux et d’armes. Les choix actuels de Voleur Assassinat incluent déjà Secare’alas dans les deux factions.
3. Vérifier les rangs proches avec les taux alternatifs, les deux mains de Secare’alas et les contrôles de canalisation. Pour le raid, vérifier séparément les familles de cibles et les anciennes simulations de sensibilité.
4. Mettre à jour les avertissements en jeu en même temps que les données recalculées. Conserver une indication d’incertitude pour les trois taux observés. L’estimation de Secare’alas reste la priorité pour une nouvelle collecte en main droite sur plusieurs personnages.

## Reproduction

Avec le cache de la campagne initiale, placer les sources WoWSims de la révision indiquée dans `_build/cache/aoe-phase1-1214/forever-b493565` et générer les fichiers Go Protobuf comme dans le Makefile de WoWSims. Les requêtes réutilisent les rotations, tenues et partenaires de la campagne initiale. Les exécutables de recherche sont compilés séparément dans `proc-probe`.

```powershell
python -P _build/aoe_proc_research.py --build
python -P _build/aoe_proc_research.py
```

Le contrôle couvre 14 configurations par faction sur deux scénarios, plus quatre essais de canalisation par faction. Il totalise **64 séries de 2 000 simulations**, sur les mêmes graines que la campagne. Les 92 lignes de `proc-probe/traces.csv` distinguent les deux écoles du Prisme. Les compteurs décrivent les impacts. Le champ `damage_per_run` est la moyenne des dégâts directs par essai. Les quatre tests Go de WoWSims ciblant Soulrip et le Prisme passent également (`go test -tags=with_db ./sim/common/forever -run 'Test(SoulripStaff|PrismOfDuality)'`).
