"""Portable integrity checks for the healer audit, independent of the local simulator."""

import csv
import json
from pathlib import Path
import unittest
from zipfile import ZipFile

DOC = Path(__file__).resolve().parents[2] / "docs/audit-forever"
TIER = {280918, 280917, 280912, 280914, 273924, 273925, 273926, 273927}
CRAFT = {273924, 273925, 273926, 273927}
VIRTUOUS = set(range(226945, 226953))


def rows(name):
    with (DOC / f"correctif-raid-2026-12-15-{name}.csv").open(
        encoding="utf-8-sig"
    ) as file:
        return list(csv.DictReader(file, delimiter=";"))


class HealerAudit(unittest.TestCase):
    def test_thresholds(self):
        data = rows("t1")
        self.assertEqual(len(data), 192)
        for row in data:
            cap = int(row["Plafond artisan"])
            self.assertLessEqual(int(row["Pièces artisan"]), cap)
            self.assertLessEqual(int(row["Pièces T1"]), 4 + cap)
            if row["Classe"] != "PRIEST":
                continue
            ids = set(map(int, list(row.values())[-8:]))
            self.assertEqual(len(ids & TIER), int(row["Pièces T1"]))
            self.assertEqual(len(ids & CRAFT), int(row["Pièces artisan"]))
            if float(row["Retard sur le meilleur"]) == 0:
                self.assertEqual(
                    ids & TIER,
                    {280918, 280917, 273924, 280914} if cap else {280918, 280917},
                )
                self.assertIn(14154, ids)

    def test_paired_trials(self):
        screen = rows("pretre")
        review = rows("pretre-controle")
        self.assertEqual((len(screen), len(review)), (660, 84))

        def key(r):
            return tuple(
                r[k] for k in ("Spécialisation", "Faction", "Armes", "Combat", "Tenue")
            )

        first = {key(r): r for r in screen}
        self.assertEqual(len(first), 660)
        for r in screen + review:
            ids = list(map(int, r["ID en ordre WoWSims"].split()))
            self.assertEqual(len(ids), 17)
            self.assertEqual(len(set(ids) & TIER), int(r["T1"]))
            self.assertEqual(len(set(ids) & CRAFT), int(r["Artisan"]))
            self.assertEqual(
                float(r["Lancements prioritaires"]) == 0, r["Combat"] == "témoin"
            )
            if r["Tenue"] == "5 gants":
                self.assertEqual(
                    set(ids) & TIER, {280918, 280917, 280912, 273925, 280914}
                )
                self.assertEqual(ids[8], 18386)
            if r["Tenue"] == "2 + 6 Vertueux":
                self.assertEqual(len(set(ids) & VIRTUOUS), 6)
        for r in review:
            previous = first[key(r)]
            self.assertEqual(r["ID en ordre WoWSims"], previous["ID en ordre WoWSims"])
            self.assertNotEqual(r["Graine"], previous["Graine"])
            self.assertEqual((r["Essais"], previous["Essais"]), ("8000", "2000"))
            if r["Combat"] == "soutenu" and r["Tenue"] == "5 gants":
                self.assertGreater(float(r["Δ vs 4"]), float(r["± 95 % vs 4"]))
            if r["Combat"] == "2 soins" and r["Tenue"] == "2 + 6 Vertueux":
                self.assertGreater(
                    float(r["Δ vs 5 gants"]), float(r["± 95 % vs 5 gants"])
                )

    def test_exports(self):
        seen = {
            tuple(int(i) for i in r["ID en ordre WoWSims"].split() if i != "0")
            for r in rows("pretre")
        }
        with ZipFile(DOC / "pretre-t1-2026-12-15.zip") as archive:
            self.assertEqual(len(archive.namelist()), 28)
            for name in archive.namelist():
                items = json.loads(archive.read(name))["items"]
                self.assertEqual(len({i["slot"] for i in items}), len(items))
                self.assertIn(tuple(i["id"] for i in items), seen)


if __name__ == "__main__":
    unittest.main()
