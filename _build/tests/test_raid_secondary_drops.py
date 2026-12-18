"""Observed raid sources must preserve the recommendations for existing pre-raid gear."""
from pathlib import Path
import sys
import unittest
from unittest.mock import patch

BUILD = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(BUILD))

import fdb
import ladders
import luaout
import phases
import raid_launch
import raid_secondary_drops


class SecondaryRaidDropsTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        with patch.object(raid_secondary_drops, "apply", return_value=set()):
            cls.before = fdb.load(BUILD / "cache/ForeverDB")
        cls.after = fdb.load(BUILD / "cache/ForeverDB")

    def test_only_extend_known_pre_raid_routes_and_preserve_rank_inputs(self):
        db = self.after
        self.assertIn(2564, db.secondary_raid_drops)
        self.assertEqual(self.before.items.keys(), db.items.keys())
        self.assertEqual(self.before.gear, db.gear)
        self.assertEqual(self.before.classes, db.classes)
        for item_id, item in db.items.items():
            old = self.before.items[item_id]
            if item_id not in db.secondary_raid_drops:
                self.assertEqual(item, old, item_id)
                continue
            with self.subTest(item=item_id):
                self.assertEqual({k:v for k,v in old.items() if k != "sources"},
                                 {k:v for k,v in item.items() if k != "sources"})
                self.assertEqual((phases.item_phase(old), phases.item_phase(item)), (0, 0))
                pre = lambda sources: [s for s in sources if phases.source_phase(s, item["name"]) == 0]
                self.assertTrue(pre(old["sources"]))
                self.assertEqual(pre(item["sources"]), pre(old["sources"]))
        for cls, spec, slot in (("ROGUE", 1, "hands"), ("MAGE", 1, "head"), ("WARRIOR", 2, "off")):
            for mode in ("pve", "pvp"):
                self.assertEqual(ladders.full_ladder(self.before, cls, spec, mode, slot),
                                 ladders.full_ladder(db, cls, spec, mode, slot))

    def test_evidence_and_serialization(self):
        records = raid_secondary_drops.read()
        onyxia = next(r for r in records["encounters"] if r["npc"] == 10184)
        self.assertEqual((records["date"], onyxia["tab"], onyxia["outOf"], onyxia["items"]["2564"]["count"]),
                         ("2026-12-18", "drops", 811, 43))
        self.assertEqual(len(onyxia["items"]), 179)
        self.assertEqual(onyxia["items"]["1203"], {
            "name": "Aegis of Stormwind", "count": 10, "kind": "armor/accessory", "bindsWhen": "equipped",
        })
        self.assertEqual(onyxia["items"]["14510"], {"name": "Pattern: Bottomless Bag", "count": 2, "kind": "recipe"})
        self.assertEqual(onyxia["classicEraSamples"], [{"outOf": 37824, "rows": 7}])
        self.assertEqual(onyxia["items"]["12691"], {"name": "Pattern: Wildthorn Mail", "count": 5, "kind": "recipe"})
        self.assertEqual(onyxia["items"]["13083"], {
            "name": "Garrett Family Crest", "count": 5, "kind": "armor/accessory", "bindsWhen": "equipped",
        })
        self.assertIn("/forever/npc=10184/onyxia#drops", onyxia["url"])
        ids = {int(number) for r in records["encounters"] for number in r["items"]}
        self.assertTrue(ids.isdisjoint({8170, 15410, 249429, 248824, 248825, 17962, 17963, 17964, 17965, 17969,
                                        21108, 15742}))  # gathering, primary loot, negative count, Classic-only
        self.assertNotIn(1973, self.after.secondary_raid_drops)
        # A second pre-raid source must still be serialized before every new raid route.
        original = self.after.items[2564]["sources"]
        second = ["w", "50", "60", "s"]
        with patch.dict(self.after.items[2564], sources=[*original, second]):
            data = luaout.items_file(self.after, {})
        row = next(line for line in data.splitlines() if line.startswith("2564|"))
        self.assertIn("m^13596^Rotgrip^0^s~w^50^60^s~d^249^Onyxia^^1^w", row)
        self.assertEqual(row.count("^Onyxia^"), 1)

    def test_primary_catalogue_owns_any_overlapping_pair(self):
        primary = {"2564": {"sources": [{"instance": 249, "encounter": "Onyxia"}]}}
        source = self.before.items[2564]["sources"]
        with patch.dict(raid_launch.read()["items"], primary), patch.dict(self.before.items, clear=True,
                                                                          values={2564: self.before.items[2564]}):
            self.assertFalse(raid_secondary_drops.apply(self.before))
        self.assertEqual(self.before.items[2564]["sources"], source)

    def test_confirmed_common_trash_drops_extend_both_raids(self):
        shared_armor = {14680, 14863, 14866, 14976, 14981, 15441}
        self.assertTrue(shared_armor <= self.after.secondary_raid_drops)
        for item in shared_armor:
            with self.subTest(item=item):
                sources = self.after.items[item]["sources"]
                for instance in ("2981", "3052"):
                    self.assertIn(["d", instance, "Trash", "", "1", "w"], sources)

    def test_new_trash_observations_keep_the_non_raid_acquisition_routes(self):
        for item, instances in ((944, {2981, 3052}), (23197, {2981, 3052}), (13023, {2981, 3052})):
            with self.subTest(item=item):
                sources = self.after.items[item]["sources"]
                self.assertEqual({int(s[1]) for s in sources if s[0] == "d" and s[2] == "Trash"
                                  and int(s[1]) in (2981, 3052)}, instances)
                self.assertEqual(phases.item_phase(self.after.items[item]), phases.PRE_RAID)
