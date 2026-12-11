import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from raid_sim_campaign import schedule_jobs


class RaidQueueTests(unittest.TestCase):
    def test_priority_window_preserves_controls_scenarios_and_other_profiles(self):
        profiles = ["WARRIOR-2-h", "PALADIN-3-h", "SHAMAN-2-a", "MAGE-1-a"]
        jobs = []
        for profile in profiles:
            for kind, item, pos, mob in [
                ("baseline", 0, -1, 0), ("baseline", 0, -1, 4), ("launch", 100, 14, 0),
                ("launch", 101, 15, 0), ("control", 10, 14, 0), ("control", 11, 15, 0),
                ("launch", 100, 14, 4),
            ]:
                jobs.append(dict(profile=profile, kind=kind, item=item, pos=pos, mob=mob, issues=[]))
        plan = {"profiles": dict.fromkeys(profiles), "jobs": jobs.copy()}
        schedule_jobs(plan)
        ordered = plan["jobs"]
        self.assertCountEqual([id(j) for j in ordered], [id(j) for j in jobs])
        first = ordered[:plan["firstWeaponReview"]["through"]]
        self.assertEqual({j["profile"] for j in first if j["kind"] == "launch"}, set(profiles))
        self.assertEqual({(j["profile"], j["pos"]) for j in first if j["kind"] == "control"},
                         {("WARRIOR-2-h", 15), ("PALADIN-3-h", 14), ("SHAMAN-2-a", 14)})
        self.assertFalse(any(j["mob"] for j in first))
        baselines = set()
        for index, j in enumerate(ordered):
            self.assertEqual(index, j["id"])
            scenario = j["profile"], j["mob"]
            if j["kind"] == "baseline":
                baselines.add(scenario)
            self.assertIn(scenario, baselines)
