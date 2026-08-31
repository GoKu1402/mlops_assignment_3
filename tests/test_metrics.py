import json
import tempfile
import unittest
from pathlib import Path

from pipeline.config import RunConfig
from pipeline.steps import collect_metrics, write_manifest


class MetricsTests(unittest.TestCase):
    def test_collect_metrics_and_manifest(self):
        with tempfile.TemporaryDirectory() as tmp:
            runs_root = Path(tmp)
            cfg = RunConfig(
                run_id="test-run",
                split="test",
                subset="verified",
                workers=2,
                model="provider/model",
                dataset_name="princeton-nlp/SWE-bench_Verified",
                runs_root=str(runs_root),
                created_at="2026-01-01T00:00:00+00:00",
            )
            run_dir = cfg.run_dir
            agent_dir = run_dir / "run-agent" / "instance-1"
            eval_dir = run_dir / "run-eval"
            agent_dir.mkdir(parents=True)
            eval_dir.mkdir(parents=True)
            cfg.write(run_dir)

            (agent_dir / "instance-1.traj.json").write_text(
                json.dumps({"info": {"model_stats": {"instance_cost": 0.25, "api_calls": 7}}})
            )
            (eval_dir / "provider__model.test-run.json").write_text(
                json.dumps(
                    {
                        "total_instances": 3,
                        "submitted_instances": 2,
                        "completed_instances": 2,
                        "resolved_instances": 1,
                        "resolved_ids": ["instance-1"],
                    }
                )
            )

            metrics = collect_metrics(cfg, run_dir)
            self.assertEqual(metrics["resolve_rate_submitted"], 0.5)
            self.assertEqual(metrics["total_api_calls"], 7)
            self.assertEqual(metrics["total_cost_usd"], 0.25)

            manifest = json.loads(write_manifest(cfg, run_dir, metrics).read_text())
            self.assertEqual(manifest["counts"]["resolved_instances"], 1)
            self.assertEqual(manifest["artifacts"]["metrics"], "metrics.json")


if __name__ == "__main__":
    unittest.main()

