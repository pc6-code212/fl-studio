"""Headless tests for the native shell's non-UI pieces.

Run with the venv313 interpreter:
    backend\\venv313\\Scripts\\python.exe native\\test_core.py
"""

from __future__ import annotations

import os
import sys
import threading
import unittest

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import numpy as np

import audio_out
import ipc
import keys
import library


class KeysTest(unittest.TestCase):
    def test_computer_keyboard_maps_to_midi(self):
        self.assertEqual(keys.key_to_note('z'), 60)
        self.assertEqual(keys.key_to_note('m'), 71)
        self.assertEqual(keys.key_to_note('q'), 72)
        self.assertEqual(keys.key_to_note(']'), 91)
        self.assertIsNone(keys.key_to_note('!'))

    def test_note_names(self):
        self.assertEqual(keys.note_name(60), 'C4')
        self.assertEqual(keys.note_name(61), 'C#4')


class LibraryTest(unittest.TestCase):
    def test_bundled_plugins_are_discovered(self):
        plugins = library.scan()
        names = {plugin.name for plugin in plugins}
        self.assertIn('Dexed', names)
        dexed = next(plugin for plugin in plugins if plugin.name == 'Dexed')
        self.assertEqual(dexed.category, 'instrument')
        self.assertTrue(os.path.exists(dexed.path))
        self.assertTrue(any(plugin.category == 'effect' for plugin in plugins))


class AudioRingTest(unittest.TestCase):
    def test_blocks_are_drained_in_order(self):
        output = audio_out.AudioOutput(48000, 2, 4)
        output.push(np.full((4, 2), 0.5, dtype=np.float32))
        out = np.zeros((8, 2), dtype=np.float32)
        output._callback(out, 8, None, None)
        self.assertTrue(np.allclose(out[:4], 0.5))
        self.assertTrue(np.allclose(out[4:], 0.0))
        self.assertEqual(output.underruns, 1)

    def test_partial_block_is_carried_over(self):
        output = audio_out.AudioOutput(48000, 2, 4)
        output.push(np.ones((4, 2), dtype=np.float32))
        first = np.zeros((2, 2), dtype=np.float32)
        output._callback(first, 2, None, None)
        second = np.zeros((4, 2), dtype=np.float32)
        output._callback(second, 4, None, None)
        self.assertTrue(np.allclose(second[:2], 1.0))
        self.assertTrue(np.allclose(second[2:], 0.0))


class IpcTest(unittest.TestCase):
    def test_commands_reach_the_host(self):
        received: list[dict] = []
        done = threading.Event()

        def handler(message):
            received.append(message)
            done.set()

        server = ipc.CommandServer(handler)
        port = server.start()
        try:
            client = ipc.HostConnection(port)
            client.note_on(64, 110, 0.5)
            self.assertTrue(done.wait(5.0))
            self.assertEqual(received[0]['type'], 'note_on')
            self.assertEqual(received[0]['note'], 64)
            client.close()
        finally:
            server.close()


if __name__ == '__main__':
    unittest.main(verbosity=2)
