import unittest
import json
from dataclasses import replace
from core.registry import load_records, targets, scan
from core.maintenance import disk, maintain, DISK, STORAGE
from core.launchers import inspect, discovered_launchers, parse_launcher_inventory, INVENTORY_COMMANDS
from core.optimizer import READ, parse_state
from test_launchers import FakeTV

class NewCinemaTests(unittest.TestCase):
    def test_registry(self):
        saved=load_records(json.dumps({'192.168.0.137:5555':{'name':'Sala','model':'TCL'},'8.8.8.8:5555':{'name':'outside'},'10.0.0.1:5555':'invalid'}))
        self.assertEqual(list(saved), ['192.168.0.137:5555'])
        self.assertEqual(saved['192.168.0.137:5555']['name'],'Sala')
        self.assertEqual(load_records('invalid'),{})
    def test_bounded_scan(self):
        ips=targets(['192.168.5.2/24','10.2.3.4/8','172.16.1.4/24','8.8.8.8/24'])
        self.assertLessEqual(len(ips),508)
        self.assertNotIn('192.168.5.2',ips)
        self.assertTrue(all(x.startswith(('192.168.5.','10.2.3.')) for x in ips))
        self.assertEqual(scan(['192.168.0.1/29'],lambda ip:ip=='192.168.0.3'),['192.168.0.3:5555'])
    def test_other_home_readonly(self):
        tv=FakeTV()
        baseline=inspect(tv)
        data=''.join(f'@@RIBBON_{i}@@\n{tv(c)}\n' for i,c in enumerate(INVENTORY_COMMANDS))+'@@RIBBON_END@@\n'
        state=parse_launcher_inventory(data+'@@ALL_HOME@@\ncom.example.launcher/.Home\n')
        state=replace(state,installed=state.installed|{'com.example.launcher'})
        self.assertEqual(discovered_launchers(state),['com.example.launcher'])
        self.assertEqual(state.current, baseline.current)
        self.assertFalse(tv.writes)
    def test_cache_guards(self):
        tv=FakeTV()
        identity=parse_state(tv(READ))[0]
        calls=[]
        measurements=iter(['/dev/block/data 10485760 8388608 2097152 80% /data','/dev/block/data 10485760 8126464 2359296 78% /data'])
        def run(cmd):
            if cmd==READ: return tv(cmd)
            calls.append(cmd)
            if cmd==DISK: return next(measurements)
            if cmd.startswith('pm trim-caches '): return ''
            raise AssertionError(cmd)
        self.assertIn('256 MiB', maintain(run,identity,'cache'))
        self.assertEqual(calls,[DISK,'pm trim-caches 2684354560 internal',DISK])
        calls.clear()
        with self.assertRaises(RuntimeError):
            maintain(run,'wrong','cache')
        self.assertFalse(calls)

if __name__=='__main__': unittest.main()
