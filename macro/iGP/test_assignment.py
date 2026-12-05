import csv
from pathlib import Path
import subprocess
import tempfile
import unittest


class AssignmentTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.temp = tempfile.TemporaryDirectory()
        cls.root = Path(cls.temp.name)
        cls.data = cls.root / "data" / "macro" / "fork"
        cls.data.mkdir(parents=True)
        source = Path(__file__).with_name("iGP-MMI.cpp")
        subprocess.run(["g++", "-std=c++11", str(source), "-o", str(cls.root / "solver")], check=True)
        (cls.data / "fork_node.csv").write_text("o,0,0\nj,200,0\nk,400,0\nd,600,0\n")
        (cls.data / "fork_link.csv").write_text(
            "in,o,j,3600,200,10,0.15,4\nshort,j,k,3600,200,8,0.15,4\n"
            "long,j,k,3600,200,12,0.15,4\nout,k,d,3600,200,10,0.15,4\n"
        )

    @classmethod
    def tearDownClass(cls):
        cls.temp.cleanup()

    def solve(self, model, demand):
        (self.root / "fork_od_1.csv").write_text(f"in,out,{demand},0,\n")
        run = subprocess.run([str(self.root / "solver"), "1", ".", "fork", "link-based", model],
                             cwd=self.root, text=True, capture_output=True, check=True)
        gap = float(run.stdout.split("UEGap: ")[-1])
        with (self.root / "paths_1.txt").open() as f:
            flows = {row[2]: float(row[3]) for row in csv.reader(f)}
        with (self.root / "UE_result_1.csv").open() as f:
            seconds = {row[0]: float(row[2]) for row in csv.reader(f)}
        return gap, flows, seconds

    def test_single_legal_turn_has_zero_gap(self):
        (self.data / "fork_connection.csv").write_text("in,short,1,30,60\nshort,out,0,1\n")
        for model in ("LIF", "CIF"):
            with self.subTest(model=model):
                gap, flows, _ = self.solve(model, 1)
                self.assertEqual(flows, {"in short out": 1})
                self.assertAlmostEqual(gap, 0)

    def test_signal_cost_in_path_choice_projection_and_gap(self):
        (self.data / "fork_connection.csv").write_text(
            "in,short,1,30,60\nshort,out,0,1\nin,long,0,1\nlong,out,0,1\n"
        )
        self.assertEqual(self.solve("LIF", 1)[1], {"in short out": 1})
        self.assertEqual(self.solve("CIF", 1)[1], {"in long out": 1})
        gap, flows, seconds = self.solve("CIF", 20)
        self.assertEqual(set(flows), {"in short out", "in long out"})
        self.assertAlmostEqual(sum(flows.values()), 20)
        costs = {path: sum(seconds[edge] for edge in path.split()) for path in flows}
        costs["in short out"] += 30**2 / (2 * 60)
        used = sum(flows[path] * costs[path] for path in flows)
        self.assertAlmostEqual(gap, 1 - 20 * min(costs.values()) / used, places=10)
        self.assertLess(abs(gap), 1e-3)


if __name__ == "__main__":
    unittest.main()
