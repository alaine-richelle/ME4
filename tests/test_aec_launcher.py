import os
from pathlib import Path
import shutil
import subprocess
import tempfile
import unittest


class EchoLauncherTests(unittest.TestCase):
    def test_route_is_unloaded_after_launcher_failure(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            launcher = root / 'run-voice-aec.sh'
            shutil.copy(Path(__file__).resolve().parents[1] / launcher.name, launcher)
            pactl = root / 'pactl'
            pactl.write_text('#!/bin/sh\nprintf "%s\\n" "$*" >> "$TEST_LOG"\n'
                             'case "$1" in load-module) echo 123;; esac\n')
            pactl.chmod(0o755)
            voice = root / 'run-voice.sh'
            voice.write_text('#!/bin/sh\n[ "$ME4_AEC_ACTIVE" = 1 ] || exit 42\nexit 7\n')
            voice.chmod(0o755)
            log = root / 'calls'
            env = dict(os.environ, ME4_PACTL=str(pactl), TEST_LOG=str(log),
                       ME4_AEC_SOURCE_MASTER='mic', ME4_AEC_SINK_MASTER='speaker')
            result = subprocess.run(['sh', str(launcher)], env=env, capture_output=True, text=True)
            self.assertEqual(result.returncode, 7)
            calls = log.read_text().splitlines()
            self.assertIn('source_master=mic', calls[2])
            self.assertIn('sink_master=speaker', calls[2])
            self.assertEqual(calls[-1], 'unload-module 123')


if __name__ == '__main__':
    unittest.main()
