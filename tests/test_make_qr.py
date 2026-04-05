import unittest
from pathlib import Path
from unittest.mock import patch

from PIL import Image

import make_qr


class MakeQrTests(unittest.TestCase):
    def test_default_output_name_uses_quiz_query_value(self):
        url = "https://my-quizzes-bcc8f.web.app/?quiz=quiz2026b1-2xj"
        self.assertEqual(make_qr.default_output_name(url), "quiz2026b1-2xj-qr")

    def test_write_qr_files_creates_png_and_svg_files(self):
        output_base = Path(".codex_test_write")
        png_path = output_base.with_suffix(".png")
        svg_path = output_base.with_suffix(".svg")
        try:
            written_png, written_svg = make_qr.write_qr_files(
                "https://my-quizzes-bcc8f.web.app/?quiz=quiz2026b1xx",
                output_base,
            )

            self.assertEqual(written_png, png_path)
            self.assertEqual(written_svg, svg_path)
            self.assertTrue(png_path.exists())
            self.assertTrue(svg_path.exists())
            with Image.open(png_path) as image:
                self.assertEqual(image.format, "PNG")
                self.assertEqual(image.size, (600, 600))
            svg_text = svg_path.read_text(encoding="utf-8")
            self.assertIn("<svg", svg_text)
            self.assertIn('viewBox="0 0 41 41"', svg_text)
        finally:
            png_path.unlink(missing_ok=True)
            svg_path.unlink(missing_ok=True)

    def test_main_uses_auto_filename_when_user_leaves_filename_blank(self):
        output_dir = Path.cwd()
        png_path = output_dir / "quiz2026b1xx-qr.png"
        svg_path = output_dir / "quiz2026b1xx-qr.svg"
        try:
            with patch("builtins.input", side_effect=[
                "https://my-quizzes-bcc8f.web.app/?quiz=quiz2026b1xx",
                "",
            ]):
                with patch("make_qr.Path.cwd", return_value=output_dir):
                    make_qr.main()

            self.assertTrue(png_path.exists())
            self.assertTrue(svg_path.exists())
        finally:
            png_path.unlink(missing_ok=True)
            svg_path.unlink(missing_ok=True)


if __name__ == "__main__":
    unittest.main()
