# Couverture des équipements de raid par WoWSims Forever

Relevé du 10 décembre 2026. La base officielle contient les **156 équipements** de l’inventaire d’ouverture, contre 1 dans la révision `07648faf`. Le nouveau moteur fournit une fiche compatible avec les caractéristiques et les effets audités pour **124 pièces**. Une réserve demeure sur **32 pièces**. Ces nombres décrivent le modèle de l’objet. Une mesure de DPS, de soins ou de menace exige également un profil valide, un combat adapté et une comparaison terminée. [Base WoWSims de la révision `362ce26a`](https://github.com/wowsims/forever/blob/362ce26ac4fd1389f65feac5bfdb630131fbfbd9/assets/database/db.json) · [Inventaire et provenance des butins](raids-2026-12-10.md)

Les dégâts minimum, maximum et la vitesse concordent pour les 26 armes avec une plage de dégâts. La simulation utilise le DPS non arrondi et les règles natives du moteur. Quatre bonus de terrain sont présents dans les fiches utilisables, sur *Fallen Grove Sabatons*, *Phantomspeaker Mask*, *Snowrunners* et *Talusguard Legplates*. Ils s’activent lorsque l’environnement du combat correspond. Les bonus d’ensemble exigent également le nombre de pièces prévu. [Application des bonus de terrain](https://github.com/wowsims/forever/blob/362ce26ac4fd1389f65feac5bfdb630131fbfbd9/sim/core/character.go) · [Bonus d’ensemble implémentés](https://github.com/wowsims/forever/blob/362ce26ac4fd1389f65feac5bfdb630131fbfbd9/sim/common/forever/item_sets_auto_gen.go)

Le contrôle des sources porte sur les 7 748 fiches et les 41 identifiants de PNJ du relevé. Sept entrées citent l’une des trois zones de raid ou l’un de ces PNJ, toutes pour Onyxia et déjà inventoriées. WoWSims n’attribue aucun équipement aux zones *Hyjal Summit* (16597) et *The Barrow Deeps* (16871). Parmi les 156 pièces, seules neuf ont une source indiquée, dont une boutique et une attribution à un autre raid. La base permet donc de vérifier les caractéristiques de beaucoup plus d’objets que leur provenance. [Données d’origine](https://github.com/wowsims/forever/blob/362ce26ac4fd1389f65feac5bfdb630131fbfbd9/assets/database/db.json)

Les réserves ci-dessous reprennent les limites de l’implémentation et des taux de déclenchement pour cette révision. La ligne « Sans réserve relevée » indique que les éléments contrôlés concordent. Les lignes mentionnant une limitation décrivent ce qui manque encore à l’objet, même lorsqu’une partie de son effet fonctionne. [Effets manquants déclarés](https://github.com/wowsims/forever/blob/362ce26ac4fd1389f65feac5bfdb630131fbfbd9/ui/sim/constants/missing_effects_auto_gen.ts) · [Taux de déclenchement](https://github.com/wowsims/forever/blob/362ce26ac4fd1389f65feac5bfdb630131fbfbd9/ui/features/gear/item_notices.tsx) · [Contrôle EasyBIS](../../_build/raid_sim_items.py)

## Profondeurs des Saisons

24 équipements, dont 5 avec réserve.

| ID | Équipement | Couverture du modèle |
|---:|---|---|
| 278992 | Barrow Bastion | Sans réserve relevée. |
| 278669 | Blackmaw Chopper | Sans réserve relevée. |
| 278931 | Breastplate of the Drowned Moon | Sans réserve relevée. |
| 279496 | Broodweaver's Sabatons | Sans réserve relevée. |
| 278666 | Crystalstring Hornbow | Sans réserve relevée. |
| 278657 | Deepwell Armguards | Sans réserve relevée. |
| 278934 | Dreadspun Legwraps | Sans réserve relevée. |
| 278961 | Earthshaker Sabatons | Sans réserve relevée. |
| 18204 | Eskhandar's Pelt | L’invocation à quatre pièces manque. |
| 278664 | Gallowsbough | Sans réserve relevée. |
| 278662 | Garb of Endless Gleam | Sans réserve relevée. |
| 278947 | Hands of the Ancestors | Sans réserve relevée. |
| 278611 | Legguards of Bitter Cold | Le bonus de critique en terrain enneigé manque. Le critique de base utilise une autre représentation dans WoWSims. |
| 278962 | Omenfur Pelt | Sans réserve relevée. |
| 279512 | Ring of Feral Hunger | Sans réserve relevée. |
| 278921 | Ring of Violet Diamonds | Sans réserve relevée. |
| 279511 | Rootsilk Cuffs | Sans réserve relevée. |
| 278656 | Snowrunners | Sans réserve relevée. |
| 278920 | Talusguard Legplates | Sans réserve relevée. |
| 278668 | The Tangleclaw | Le bonus de 14 aux dégâts des sorts contre les Bêtes manque dans la fiche WoWSims. |
| 278963 | Totem of Elders | La prolongation de Horion de flammes est implémentée. Son éventuel plafond en jeu reste à confirmer. |
| 278932 | Undertow Legplates | Sans réserve relevée. |
| 278938 | Venomclasp Gauntlets | Dissipation de poison sur déclenchement. |
| 278616 | Winterhide Cinch | Sans réserve relevée. |

## Sommet d’Hyjal

115 équipements, dont 20 avec réserve.

| ID | Équipement | Couverture du modèle |
|---:|---|---|
| 280206 | Abysswalker Greathammer | Fréquence observée de 1,7 déclenchement/minute encore provisoire. Le proc inflige des dégâts triples aux Démons et aux Morts-vivants. |
| 278300 | Astral Bindings | Sans réserve relevée. |
| 278539 | Astral Veil | Sans réserve relevée. |
| 278209 | Bandalar's Grasp | Sans réserve relevée. |
| 278435 | Bands of the Abyss | Sans réserve relevée. |
| 278416 | Belt of Faded Steps | Sans réserve relevée. |
| 278513 | Belt of Fallen Kingdoms | Sans réserve relevée. |
| 278251 | Blightbark Hauberk | Sans réserve relevée. |
| 278503 | Boots of Hidden Tracks | Bonus de camouflage. |
| 278216 | Bulwark of Lost Seasons | La riposte du bouclier dépend de la saison. Seule une variante est couverte. |
| 278428 | Cincture of Possession | Sans réserve relevée. |
| 278412 | Cloak of the Unerring | Sans réserve relevée. |
| 278500 | Convergence Plate | Sans réserve relevée. |
| 278313 | Cowl of Winter's Grace | Sans réserve relevée. |
| 278302 | Crown of the Crescent Hunt | Sans réserve relevée. |
| 278275 | Cuirass of the Broken Oath | Sans réserve relevée. |
| 280213 | Darkened Apotheosis Signet | Résistance à la peur. |
| 278545 | Dawnbloom Bracers | Bonus diurne aux dégâts et aux soins. |
| 278270 | Decayer's Drape | Sans réserve relevée. |
| 278405 | Despair's End | Sans réserve relevée. |
| 278215 | Drape of the Black Thorn | Sans réserve relevée. |
| 278227 | Dreadmire Hatchet | Sans réserve relevée. |
| 279513 | Dream's Divide | Sans réserve relevée. |
| 278429 | Dreambound Husk | Sans réserve relevée. |
| 278206 | Dreamcaller's Visage | Sans réserve relevée. |
| 278202 | Dreampiercer | Dissipation sur déclenchement. |
| 279486 | Dynastic Breastplate | Sans réserve relevée. |
| 18202 | Eskhandar's Left Claw | Le saignement est simulé. Le ralentissement et l’invocation à quatre pièces manquent. Fréquence reprise de Vanilla. |
| 18203 | Eskhandar's Right Claw | L’invocation à quatre pièces manque. Fréquence de la hâte reprise de Vanilla. |
| 278221 | Eventide Blade | Sans réserve relevée. |
| 278253 | Fallen Grove Sabatons | Sans réserve relevée. |
| 278219 | Featherstorm Longbow | Déclenchement de Storm Shot. |
| 278254 | Footwraps of the Fallen Watch | Sans réserve relevée. |
| 278480 | Foreststalker Treads | Bonus de camouflage sur terrain forestier. |
| 279517 | Frost Giant Belt | Sans réserve relevée. |
| 278312 | Frozen Shoulderpads | Sans réserve relevée. |
| 278424 | Girdle of the Drowned | Sans réserve relevée. |
| 278426 | Gloomrunner's Ring | Sans réserve relevée. |
| 279485 | Gloves of Unbound Thought | Sans réserve relevée. |
| 278390 | Godhunter Grips | Sans réserve relevée. |
| 278475 | Gorget of Remorse | Sans réserve relevée. |
| 278211 | Grovewalker Treads | Vitesse de déplacement sur terrain forestier. |
| 278228 | Halberd of Regret | Sans réserve relevée. |
| 278432 | Helm of the Empty Vessel | Sans réserve relevée. |
| 278417 | Helm of the Murkwatch | Sans réserve relevée. |
| 278247 | Hood of Twisted Renewal | Sans réserve relevée. |
| 278207 | Ironoak Breastplate | Sans réserve relevée. |
| 278511 | Kaldorei Resistance Leggings | Sans réserve relevée. |
| 278508 | Last Seer's Handwraps | Sans réserve relevée. |
| 278443 | Leggings of Ancient Council | Sans réserve relevée. |
| 278436 | Leggings of Borrowed Flesh | Résistance au charme. |
| 278248 | Leggings of Forgotten Duty | Sans réserve relevée. |
| 278319 | Leggings of the White Summit | Sans réserve relevée. |
| 278267 | Legguards of the Last Stand | Sans réserve relevée. |
| 278266 | Legionstriders | Sans réserve relevée. |
| 278474 | Legplates of Mourning | Sans réserve relevée. |
| 278205 | Longwatch Handguards | Sans réserve relevée. |
| 278212 | Mantle of the Greatstag | Sans réserve relevée. |
| 278413 | Mirewoven Mitts | Sans réserve relevée. |
| 278414 | Miststalker Leggings | Sans réserve relevée. |
| 278524 | Moon Guard Warhelm | Sans réserve relevée. |
| 278520 | Moonscribe Trousers | Sans réserve relevée. |
| 278306 | Moonstep Slippers | Sans réserve relevée. |
| 278210 | Moonwake Bands | Sans réserve relevée. |
| 278203 | Moonwoven Leggings | Bonus nocturne aux dégâts et aux soins. |
| 279518 | Nordrassil's Ward | Sans réserve relevée. |
| 278538 | Oath of Elune | Sans réserve relevée. |
| 278419 | Old Gloomlurker Eye | Détection du camouflage à l’activation. |
| 279516 | Overgrowth Leggings | Sans réserve relevée. |
| 278425 | Patient Terror Pauldrons | Sans réserve relevée. |
| 278431 | Pauldrons of the Hollow God | Sans réserve relevée. |
| 278259 | Phantom Commander Cloak | Résistance à la peur. |
| 278450 | Phantomspeaker Mask | Sans réserve relevée. |
| 278304 | Prism of Duality | Déclenchement conditionnel des dégâts de Nature ou des Arcanes. |
| 278311 | Ring of Last Light | Sans réserve relevée. |
| 278420 | Robe of Unseen Whispers | Sans réserve relevée. |
| 278299 | Robe of Veiled Stars | Sans réserve relevée. |
| 278236 | Robe of Withered Boughs | Résistance aux immobilisations et ralentissements. |
| 278456 | Rootbinder's Boots | Immobilisation de l’attaquant. |
| 278240 | Rootbound Girdle | Sans réserve relevée. |
| 278214 | Rootbreaker Boots | Sans réserve relevée. |
| 278218 | Rumination | La seconde frappe existe. Son déclenchement sur une technique ratée et son interaction avec les autres effets restent à confirmer. |
| 278208 | Seed of Eternity | Sans réserve relevée. |
| 278271 | Seed of Unreason | Sans réserve relevée. |
| 278303 | Shattering Star Girdle | Sans réserve relevée. |
| 279484 | Shawl of the Seventh Vision | Sans réserve relevée. |
| 278546 | Shockseed Amulet | Sans réserve relevée. |
| 278463 | Shriekstep Slippers | Sans réserve relevée. |
| 278514 | Shroud of Bygone Thrones | Sans réserve relevée. |
| 278317 | Shroud of Vitality | Sans réserve relevée. |
| 278473 | Sky-Shorn Bracers | Sans réserve relevée. |
| 278477 | Sorlandris, Branch of a Thousand Shapes | Sans réserve relevée. |
| 278229 | Soulrip Staff | Dégâts d’ombre conditionnels et drain de mana. |
| 278421 | Spaulders of Lost Paths | Sans réserve relevée. |
| 278410 | Spaulders of the King's Hunt | Sans réserve relevée. |
| 278434 | Specterskin Bracers | Sans réserve relevée. |
| 279491 | Stagspeaker Sash | Sans réserve relevée. |
| 278496 | Starbreaker Gauntlets | Sans réserve relevée. |
| 278213 | Stormroot Bindings | Sans réserve relevée. |
| 278220 | Stormwraith's Talon | Sans réserve relevée. |
| 278418 | Suffocating Gauntlets | Sans réserve relevée. |
| 278442 | Sunken Spaulders | Sans réserve relevée. |
| 278280 | Tempestwing Circlet | Sans réserve relevée. |
| 278238 | Thornrot Treads | Sans réserve relevée. |
| 278510 | Thunderwake Handguards | Sans réserve relevée. |
| 278440 | Totem of The Undergrove | Sans réserve relevée. |
| 278449 | Tunic of the Restless | Sans réserve relevée. |
| 278264 | Vaelorian's Clutches | Sans réserve relevée. |
| 272403 | Valiant's Waistguard | Sans réserve relevée. |
| 278509 | Vest of the Lightless Sky | Sans réserve relevée. |
| 278541 | Vest of Unshackled Beasts | Sans réserve relevée. |
| 278519 | Votive Ring | Sans réserve relevée. |
| 278305 | Wand of Pale Light | Sans réserve relevée. |
| 278204 | Wildkeeper's Cord | Sans réserve relevée. |
| 278260 | Wraithfang Knives | Sans réserve relevée. |

## Repaire d’Onyxia

17 équipements, dont 7 avec réserve.

| ID | Équipement | Couverture du modèle |
|---:|---|---|
| 17067 | Ancient Cornerstone Grimoire | Invocation du squelette prise en compte. Le second effet d’équipement manque. |
| 279047 | Black Court Bindings | Sans réserve relevée. |
| 278549 | Bracers of Royal Authority | Sans réserve relevée. |
| 17068 | Deathbringer | Fréquence de déclenchement reprise de Vanilla. |
| 228162 | Deceit | La diversion par le mannequin ne couvre pas la redirection de la cible. |
| 228165 | Dragonslayer's Javelin | Sans réserve relevée. |
| 18205 | Eskhandar's Collar | L’invocation à quatre pièces manque. |
| 278552 | Grips of Influence | Sans réserve relevée. |
| 228166 | Key to the Kingdom | L’ouverture des serrures est hors du combat simulé. |
| 278551 | Matron's Call | Le déclenchement du dragonnet sur un sort de soin manque. |
| 278553 | Prestor's Stride | Sans réserve relevée. |
| 278550 | Regent's Veil | Sans réserve relevée. |
| 18813 | Ring of Binding | Sans réserve relevée. |
| 17078 | Sapphiron Drape | Sans réserve relevée. |
| 278548 | Sash of the Broodmother | Sans réserve relevée. |
| 17064 | Shard of the Scale | Sans réserve relevée. |
| 17075 | Vis'kag the Bloodletter | Fréquence de déclenchement reprise de Vanilla. |
