import io
from pathlib import Path
import sys
import tempfile
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "skills" /
                       "valorant-rife-highlights" / "scripts"))
from smooth import batches, destination


class FullVideoTests(unittest.TestCase):
    def test_batch_joins_and_duration(self):
        for fps in (24, 25, 30, 50, 60, 120):
            for n in (fps * 2 - 1, fps * 2, fps * 2 + 1, fps * 5 + 3):
                with self.subTest(fps=fps, n=n):
                    data = [i.to_bytes(3, "little") for i in range(n)]
                    stream = io.BytesIO(b"".join(data))
                    target = round(n * 120 / fps)
                    parts = list(batches(stream, 1, 1, fps, target))
                    self.assertEqual(sum(p[1] for p in parts), target)
                    joined = parts[0][0][:]
                    for block, _, _ in parts[1:]:
                        self.assertEqual(joined[-1], block[0])
                        joined.extend(block[1:])
                    self.assertEqual(joined, data)

    def test_existing_results_survive(self):
        with tempfile.TemporaryDirectory() as tmp:
            source = Path(tmp) / "movie.mp4"
            first = destination(source)
            first.write_bytes(b"original")
            self.assertNotEqual(first, destination(source))
            self.assertEqual(first.read_bytes(), b"original")
