import contextlib
import io
import json
import os
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch
import p4_run_all as runner


class RunnerTests(unittest.TestCase):
    def test_relative_output_uses_caller_directory(self):
        with tempfile.TemporaryDirectory() as tmp:
            previous = Path.cwd()
            os.chdir(tmp)
            calls = []
            def fake(command, cwd):
                calls.append(command)
                return {'returnCode': 0}
            try:
                with patch.object(sys, 'argv', ['runner', '--output-dir', 'result']), patch.object(runner, 'run', fake), contextlib.redirect_stdout(io.StringIO()):
                    self.assertEqual(runner.main(), 0)
                self.assertTrue((Path(tmp) / 'result/manifest.json').is_file())
                for command in calls:
                    for flag in ('--labels', '--output'):
                        if flag in command:
                            self.assertTrue(Path(command[command.index(flag) + 1]).is_absolute())
            finally:
                os.chdir(previous)

    def test_existing_evidence_is_never_overwritten(self):
        with tempfile.TemporaryDirectory() as tmp:
            marker = Path(tmp) / 'manifest.json'
            marker.write_text('old evidence')
            with patch.object(sys, 'argv', ['runner', '--output-dir', tmp]), patch.object(runner, 'run') as run, contextlib.redirect_stderr(io.StringIO()):
                with self.assertRaises(SystemExit):
                    runner.main()
                run.assert_not_called()
            self.assertEqual(marker.read_text(), 'old evidence')

    def test_failed_step_records_failure_and_stops_the_pipeline(self):
        successful_step = {"returnCode": 0, "stdout": "", "stderr": ""}
        failed_step = {"returnCode": 2, "stdout": "", "stderr": "test step failed"}
        with tempfile.TemporaryDirectory() as directory:
            output = Path(directory) / "result"
            stdout = io.StringIO()
            with (
                patch.object(sys, "argv", ["runner", "--output-dir", str(output)]),
                patch.object(runner, "run", side_effect=[successful_step, failed_step]) as run,
                contextlib.redirect_stdout(stdout),
            ):
                self.assertEqual(runner.main(), 1)

            manifest = json.loads((output / "manifest.json").read_text(encoding="utf-8"))
            self.assertEqual(manifest, json.loads(stdout.getvalue()))
            self.assertEqual(manifest["status"], "FAIL")
            self.assertIs(manifest["syntheticOnly"], True)
            self.assertEqual(manifest["steps"], [successful_step, failed_step])
            self.assertNotIn("artifacts", manifest)
            self.assertEqual(run.call_count, 2)
