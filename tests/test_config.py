import tempfile
import unittest
from pathlib import Path

from pipeline.config import RunConfig, build_run_config, dataset_name_for_subset


class ConfigTests(unittest.TestCase):
    def test_subset_resolution_and_validation(self):
        self.assertEqual(
            dataset_name_for_subset(" VERIFIED "),
            "princeton-nlp/SWE-bench_Verified",
        )
        with self.assertRaises(ValueError):
            dataset_name_for_subset("unknown")

    def test_config_round_trip(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            cfg = build_run_config(
                {
                    "run_id": "portfolio-test",
                    "subset": "lite",
                    "split": "test",
                    "workers": "2",
                    "runs_root": str(root / "runs"),
                },
                project_root=root,
            )
            cfg.write()
            restored = RunConfig.read(cfg.run_dir)
            self.assertEqual(restored.run_id, "portfolio-test")
            self.assertEqual(restored.workers, 2)
            self.assertEqual(restored.dataset_name, "princeton-nlp/SWE-bench_Lite")


if __name__ == "__main__":
    unittest.main()

