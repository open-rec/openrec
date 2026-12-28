import importlib.util
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
import zipfile

SCRIPT = Path(__file__).resolve().parents[1] / 'runtime/local-source-compose.py'
spec = importlib.util.spec_from_file_location('local_source_compose', SCRIPT)
module = importlib.util.module_from_spec(spec)
spec.loader.exec_module(module)


class LocalSourceComposeTest(unittest.TestCase):
    @unittest.skipUnless(sys.platform == 'linux', 'Linux descriptor table')
    def test_server_launcher_preserves_pid_arguments_and_file_limit(self):
        import resource

        _, hard_limit = resource.getrlimit(resource.RLIMIT_NOFILE)
        launcher = SCRIPT.parents[3] / 'rec-server/docker-entrypoint.sh'
        with tempfile.TemporaryDirectory() as directory:
            java = Path(directory) / 'java'
            java.write_text('''#!/bin/bash
set -eu
[[ ! -L /proc/$$/fd/1023 ]]
printf '%s\\n' "$$" "$(ulimit -Sn)" "$@"
grep '^FDSize:' /proc/$$/status
''')
            java.chmod(0o755)
            env = dict(os.environ, PATH=directory + os.pathsep + os.environ['PATH'])
            for limit in ('512', '1024'):
                with self.subTest(limit=limit):
                    if hard_limit != resource.RLIM_INFINITY and hard_limit < int(limit):
                        self.skipTest('hard file limit below test setting')
                    cmd = ['/bin/bash', '-c', 'ulimit -Sn "$1" && exec /bin/bash "$2" "two words" ""',
                           'launch', limit, str(launcher)]
                    with subprocess.Popen(cmd, env=env, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                                          text=True) as process:
                        output, errors = process.communicate(timeout=10)
                    self.assertEqual(process.returncode, 0, errors)
                    self.assertEqual(errors, '')
                    lines = output.splitlines()
                    self.assertEqual(lines[:-1], [
                        str(process.pid), limit,
                        '-Dopenrec.operation.plugin=/opt/openrec/plugins/rec-contrib.jar',
                        '-jar', '/opt/openrec/rec-server.jar', 'two words', '',
                    ])
                    if limit == '1024':
                        self.assertGreaterEqual(int(lines[-1].split()[1]), 1024)

    def test_both_modes_mount_current_code_without_nested_readonly_mounts(self):
        with tempfile.TemporaryDirectory() as directory:
            workspace = Path(directory)
            for mode in ('standalone', 'cluster'):
                state = workspace / mode
                algorithm = state / 'build/rec-algorithm'
                (algorithm / 'algorithm').mkdir(parents=True)
                (algorithm / 'algorithm/__init__.py').write_text('VERSION = "current"\n')
                services = module.generate(workspace, state, mode)['services']
                self.assertEqual('rank-engine' in services, mode == 'cluster')
                server = services['rec-server']
                launcher = '/opt/openrec/docker-entrypoint.sh'
                self.assertEqual(server['entrypoint'], ['/bin/bash', launcher])
                mounts = {v['target']: v['source'] for v in server['volumes']}
                self.assertEqual(mounts[launcher], str(workspace / 'rec-server/docker-entrypoint.sh'))
                for service in services.values():
                    targets = [Path(volume['target']) for volume in service['volumes']]
                    for target in targets:
                        self.assertFalse(any(parent in targets for parent in target.parents))
                    for volume in service['volumes']:
                        self.assertTrue(volume['read_only'])
                        self.assertFalse(volume['bind']['create_host_path'])
                if mode == 'cluster':
                    with zipfile.ZipFile(algorithm / 'rec-algorithm.zip') as archive:
                        self.assertEqual(archive.namelist(), ['algorithm/__init__.py'])
                        self.assertIn(b'current', archive.read('algorithm/__init__.py'))


if __name__ == '__main__':
    unittest.main()
