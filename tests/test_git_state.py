import subprocess
import tempfile
import unittest
from pathlib import Path

from yorpdev.git_state import GitState,StateError
from yorpdev.ledger import Ledger,Denied

class GitStateTests(unittest.TestCase):
    def test_remote_restart_and_stale_writer(self):
        with tempfile.TemporaryDirectory() as directory:
            root=Path(directory)
            def git(repo,*args):
                subprocess.run(["git","-C",str(repo),*args],check=True,
                               stdout=subprocess.PIPE,stderr=subprocess.PIPE)
            remote=root/"remote.git"
            remote.mkdir()
            git(remote,"init","--bare")
            first=root/"first"
            first.mkdir()
            git(first,"init")
            git(first,"remote","add","origin",str(remote))
            git(first,"-c","user.name=Test","-c","user.email=test@example.invalid",
                "commit","--allow-empty","-m","Initial state")
            git(first,"push","origin","HEAD:refs/heads/state/yorpdev")
            state=GitState(first)
            path=root/"first.sqlite"
            ledger=Ledger(path)
            ledger.set_stop(False,100,"Synthetic only")
            claim=ledger.claim("synthetic","request",101)
            saved=state.save(path,state.head(),initialize=True)
            second=root/"second"
            second.mkdir()
            git(second,"init")
            git(second,"remote","add","origin",str(remote))
            state2=GitState(second)
            path2=root/"second.sqlite"
            self.assertEqual(state2.restore(path2),saved)
            resumed=Ledger(path2)
            with self.assertRaises(Denied):
                resumed.claim("another","request2",102)
            resumed.settle(claim,102,"failed","Synthetic worker terminated")
            state2.save(path2,saved)
            with self.assertRaises(StateError):
                state.save(path,saved)
            path3=root/"third.sqlite"
            state.restore(path3)
            self.assertEqual(Ledger(path3).snapshot()["runs"][0]["status"],"failed")
