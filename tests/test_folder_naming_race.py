# Copyright (c) 2025, Vienna University of Technology (TU Wien), Department
# of Geodesy and Geoinformation (GEO).
# All rights reserved.

# THIS SOFTWARE IS PROVIDED BY THE COPYRIGHT HOLDERS AND CONTRIBUTORS "AS IS"
# AND ANY EXPRESS OR IMPLIED WARRANTIES, INCLUDING, BUT NOT LIMITED TO, THE
# IMPLIED WARRANTIES OF MERCHANTABILITY AND FITNESS FOR A PARTICULAR PURPOSE
# ARE DISCLAIMED. IN NO EVENT SHALL VIENNA UNIVERSITY OF TECHNOLOGY,
# DEPARTMENT OF GEODESY AND GEOINFORMATION BE LIABLE FOR ANY DIRECT, INDIRECT,
# INCIDENTAL, SPECIAL, EXEMPLARY, OR CONSEQUENTIAL DAMAGES (INCLUDING, BUT NOT
# LIMITED TO, PROCUREMENT OF SUBSTITUTE GOODS OR SERVICES; LOSS OF USE, DATA,
# OR PROFITS; OR BUSINESS INTERRUPTION) HOWEVER CAUSED AND ON ANY THEORY OF
# LIABILITY, WHETHER IN CONTRACT, STRICT LIABILITY, OR TORT (INCLUDING
# NEGLIGENCE OR OTHERWISE) ARISING IN ANY WAY OUT OF THE USE OF THIS SOFTWARE,
# EVEN IF ADVISED OF THE POSSIBILITY OF SUCH DAMAGE.

import os
import shutil
import tempfile
import threading
import unittest

import geopathfinder.folder_naming as folder_naming
from geopathfinder.folder_naming import SmartPath, SmartTree


class TestMakeDirRace(unittest.TestCase):
    """Directory creation must be safe when several tasks create the same
    folder at the same time (e.g. distributed tasks on an HPC)."""

    def setUp(self):
        self.tmp = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, self.tmp, ignore_errors=True)

    def _smart_path(self, make_dir=False):
        levels = {'root': self.tmp, 'tile': 'E048N012T6'}
        return SmartPath(levels, ['root', 'tile'], make_dir=make_dir)

    def test_make_dir_tolerates_directory_created_by_another_task(self):
        # Reproduce the race window: os.path.exists() still reports False
        # although another task has already created the directory.
        sp = self._smart_path()
        os.makedirs(sp.directory)
        original_exists = folder_naming.os.path.exists

        def stale_exists(path):
            if path == sp.directory:
                return False
            return original_exists(path)

        folder_naming.os.path.exists = stale_exists
        try:
            sp.make_dir()
        finally:
            folder_naming.os.path.exists = original_exists

        self.assertTrue(os.path.isdir(sp.directory))

    def test_build_levels_tolerates_directory_created_by_another_task(self):
        sp = self._smart_path()
        target = sp.build_levels(level='tile')
        os.makedirs(target)
        original_exists = folder_naming.os.path.exists

        def stale_exists(path):
            if path == target:
                return False
            return original_exists(path)

        folder_naming.os.path.exists = stale_exists
        try:
            result = sp.build_levels(level='tile', make_dir=True)
        finally:
            folder_naming.os.path.exists = original_exists

        self.assertEqual(result, target)
        self.assertTrue(os.path.isdir(target))

    def test_smart_tree_root_tolerates_directory_created_by_another_task(self):
        root = os.path.join(self.tmp, 'tree_root')
        os.makedirs(root)
        original_exists = folder_naming.os.path.exists

        def stale_exists(path):
            if path == root:
                return False
            return original_exists(path)

        folder_naming.os.path.exists = stale_exists
        try:
            tree = SmartTree(root, ['root', 'tile'], make_dir=True)
        finally:
            folder_naming.os.path.exists = original_exists

        self.assertEqual(tree.root, root)
        self.assertTrue(os.path.isdir(root))

    def test_make_dir_parallel_tasks(self):
        levels = {'root': self.tmp, 'tile': 'E048N012T6', 'var': 'VV'}
        n_tasks = 8
        barrier = threading.Barrier(n_tasks)
        errors = []

        def create():
            try:
                barrier.wait(timeout=10)
                SmartPath(levels, ['root', 'tile', 'var'], make_dir=True)
            except Exception as exc:  # pragma: no cover - only hit on a race
                errors.append(exc)

        threads = [threading.Thread(target=create) for _ in range(n_tasks)]
        for thread in threads:
            thread.start()
        for thread in threads:
            thread.join(timeout=30)

        self.assertEqual(errors, [])
        expected = os.path.join(self.tmp, 'E048N012T6', 'VV')
        self.assertTrue(os.path.isdir(expected))


if __name__ == '__main__':
    unittest.main()
