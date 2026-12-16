import unittest
from experiments.shift.replay import audit, coverage, OUT, read_json
from experiments.shift.runner import decide, drive, read, edges, orbit
from rl.wire import Rejected


class Shift(unittest.TestCase):
    def test_split_rejects_isomorphic_leak(self):
        split = read_json(OUT/"split.json")
        root = split["known"][0]
        split["test"][0] = min(orbit(edges(root)) - {root})
        with self.assertRaisesRegex(Rejected, "Isomorphic"):
            coverage([], split)

    def test_no_catalog_answer_without_budget(self):
        bits = "0001010110"
        catalog = {bits: [read(edges(bits),1,None,p) for p in range(15)]}
        result = drive(decide("degree",catalog,None), self.fail, range(15), 0)
        self.assertEqual(result["status"], "budget_exhausted")

    def test_unread_faults_reproduce_clean_transcript(self):
        report = audit()
        self.assertEqual(report, read_json(OUT/"report.json"))
        samples = read_json(OUT/"samples.json")
        clean = {}
        misses = 0
        for i, mode, budget, status, value, events, cost in read_json(OUT/"traces.json"):
            if mode != "degree" or budget != 15:
                continue
            group, _, bits, _, changed = samples[i]
            if group == "known":
                clean[bits] = events
            if group == "corruption" and status == "identified":
                self.assertEqual(value, bits)
                self.assertNotIn(changed, [p for p,_ in events])
                self.assertEqual(clean[bits], events)
                misses += 1
        self.assertEqual(misses, 72*15-report["budgets"]["15"]["degree"]["known"]["measurements"])
