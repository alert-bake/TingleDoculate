import unittest

from tingledoculate.kennel import _edge_geometry\nfrom tingledoculate.parser import make_markdown_parser, render_markdown


class KennelTests(unittest.TestCase):
    def test_mermaid_kennel_renders_svg(self):
        markdown = """|```mermaid
graph TD
    A[Markdown] --> B[TingleDoculate]
    B -->|renders| C[Website]
|```"""
        parser = make_markdown_parser({"html": False}, {"enabled": False})
        rendered = render_markdown(parser, markdown)
        self.assertIn('<figure class="kennel kennel-mermaid">', rendered)
        self.assertIn("<svg", rendered)
        self.assertIn("Markdown", rendered)
        self.assertIn("TingleDoculate", rendered)
        self.assertIn("renders", rendered)
        self.assertNotIn("TINGLEKENNELINTERNAL", rendered)

    def test_edges_connect_to_facing_sides_for_horizontal_nodes(self):
        path, label_x, label_y = _edge_geometry((0, 0), (220, 0), 132, 54)
        self.assertEqual(path, "M132 27 H176 V27 H220")
        self.assertEqual((label_x, label_y), (176, 27))

    def test_edges_connect_when_direction_is_reversed(self):
        path, _, _ = _edge_geometry((220, 0), (0, 0), 132, 54)
        self.assertEqual(path, "M220 27 H110 V27 H132")

    def test_edges_connect_to_top_and_bottom_for_vertical_nodes(self):
        down, _, _ = _edge_geometry((0, 0), (0, 146), 132, 54)
        up, _, _ = _edge_geometry((0, 146), (0, 0), 132, 54)
        self.assertEqual(down, "M66 54 V100 H66 V146")
        self.assertEqual(up, "M66 146 V100 H66 V54")

    def test_normal_fence_still_displays_source(self):
        markdown = """```mermaid
graph TD
    A[Markdown] --> B[Website]
```"""
        parser = make_markdown_parser({"html": False}, {"enabled": False})
        rendered = render_markdown(parser, markdown)
        self.assertIn("<pre><code", rendered)
        self.assertIn("graph TD", rendered)
        self.assertNotIn("<svg", rendered)

    def test_kennel_labels_are_escaped(self):
        markdown = """|```mermaid
graph TD
    A[<script>alert(1)</script>]
|```"""
        parser = make_markdown_parser({"html": False}, {"enabled": False})
        rendered = render_markdown(parser, markdown)
        self.assertIn("&lt;script&gt;", rendered)
        self.assertNotIn("<script>", rendered)

    def test_html_sanitization_does_not_strip_generated_kennel_svg(self):
        markdown = """|```mermaid
graph TD
    A[Safe] --> B[SVG]
|```"""
        parser = make_markdown_parser({"html": True}, {"enabled": False})
        rendered = render_markdown(parser, markdown, {"html": True})
        self.assertIn("<svg", rendered)
        self.assertIn("viewBox=", rendered)


if __name__ == "__main__":
    unittest.main()
