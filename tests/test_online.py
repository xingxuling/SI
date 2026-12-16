import unittest
from unittest.mock import Mock

from experiments.online.policy import decide
from experiments.online.provider import drive
from experiments.online.replay import audit, read_json, OUT

P = ("x", "y", "z")
TABLE = {(): "x", ("r1",): "stop"}
SIG = dict(x="r1", y="r2", z="r0")


def policy(mode="single", choices=None, recognize=None):
    return decide(mode, P, TABLE, {("r1",): choices or [(1, SIG)]}, "y",
                  lambda a, b: "accept" if a == b else ["inspect", "y"], recognize)


class Online(unittest.TestCase):
    def test_identical_prefix_hidden_changes(self):
        traces = []
        for y in ("r2", "r3"):
            sensor = Mock(side_effect=dict(SIG, y=y).__getitem__)
            result = drive(policy(), sensor, P, 1)
            sensor.assert_called_once_with("x")
            self.assertEqual(result["events"][-1], ["y", None, "blocked", 0])
            traces.append(result)
        self.assertEqual(*traces)

    def test_no_full_signature_on_last_conflict(self):
        classify = Mock()
        result = drive(policy(recognize=classify), dict(SIG, y="r3").__getitem__, P, 2)
        classify.assert_not_called()
        self.assertEqual(result["status"], "budget_exhausted")
        self.assertEqual(result["events"][-1], ["z", None, "blocked", 0])

    def test_exact_budget_allows_answer(self):
        result = drive(policy(), SIG.__getitem__, P, 2)
        self.assertEqual((result["status"], result["cost"]), ("identified", 2))

    def test_collision(self):
        result = drive(policy(choices=[(2, SIG), (1, SIG)]), SIG.__getitem__, P, 3)
        self.assertEqual((result["status"], result["value"]), ("ambiguous", [1, 2]))

    def test_cache_and_stall(self):
        def repeat():
            while True:
                yield "x"
        sensor = Mock(return_value="r1")
        result = drive(repeat(), sensor, P, 1, limit=3)
        sensor.assert_called_once_with("x")
        self.assertEqual([e[2] for e in result["events"]], ["measured", "cached", "cached"])
        self.assertEqual(result["value"], "step_limit")

    def test_errors_are_not_unknown(self):
        for sensor, reason in [(Mock(return_value="r4"), "invalid_reading"),
                               (Mock(side_effect=OSError), "sensor:OSError")]:
            result = drive(policy(), sensor, P, 1)
            self.assertEqual((result["status"], result["value"]), ("error", reason))
        self.assertEqual(drive(policy(), SIG.__getitem__, (), 1)["value"], "invalid_probe")
        self.assertEqual(drive(policy(), lambda _: "r0", P, 1)["value"], "policy:KeyError")

    def test_all_archived_trials(self):
        self.assertEqual(audit(), read_json(OUT/"report.json"))
