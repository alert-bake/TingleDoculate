import html
import unittest
from pathlib import Path
import json
from unittest.mock import patch

from tingledoculate.kennel import render_mermaid
from tingledoculate.parser import make_markdown_parser, render_markdown


class MermaidRendererTests(unittest.TestCase):
    def test_mermaid_kennel_uses_cli_and_embeds_sanitized_svg(self):
        svg = (
            '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 100 80">'
            '<script>alert(1)</script><foreignObject><div>bad</div></foreignObject>'
            '<g class="node"><rect x="1" y="2" width="20" height="10"/>'
            '<text x="5" y="8">Safe label</text></g></svg>'
        )

        observed_config = []

        def fake_run(args, **kwargs):
            config_path = Path(args[args.index("-c") + 1])
            observed_config.append(json.loads(config_path.read_text(encoding="utf-8")))
            output = Path(args[args.index("-o") + 1])
            output.write_text(svg, encoding="utf-8")
            class Result:
                returncode = 0
                stdout = ""
                stderr = ""
            return Result()

        with patch("tingledoculate.kennel.shutil.which", return_value="/usr/bin/mmdc"), patch(
            "tingledoculate.kennel.subprocess.run", side_effect=fake_run
        ) as run:
            parser = make_markdown_parser({"html": False}, {"enabled": False})
            rendered = render_markdown(
                parser,
                "|\\u0060\\u0060\\u0060mermaid\\ngraph TD\\n A[Start] --> B[End]\\n|\\u0060\\u0060\\u0060",
            )
        self.assertIn('<figure class="kennel kennel-mermaid">', rendered)
        self.assertIn("<svg", rendered)
        self.assertIn("Safe label", rendered)
        self.assertNotIn("<script", rendered)
        self.assertNotIn("foreignObject", rendered)
        self.assertEqual(run.call_args.kwargs["timeout"], 60)
        self.assertEqual(observed_config[0]["securityLevel"], "strict")
        self.assertFalse(observed_config[0]["htmlLabels"])

    def test_no_sandbox_is_opt_in_and_passed_to_puppeteer(self):
        svg = '<svg xmlns="http://www.w3.org/2000/svg"><text>ok</text></svg>'
        observed = {}

        def fake_run(args, **kwargs):
            observed["args"] = args
            puppeteer_path = Path(args[args.index("-p") + 1])
            observed["puppeteer"] = json.loads(puppeteer_path.read_text(encoding="utf-8"))
            Path(args[args.index("-o") + 1]).write_text(svg, encoding="utf-8")
            class Result:
                returncode = 0
                stdout = ""
                stderr = ""
            return Result()

        with patch("tingledoculate.kennel.shutil.which", return_value="/usr/bin/mmdc"), patch(
            "tingledoculate.kennel.subprocess.run", side_effect=fake_run
        ):
            render_mermaid("flowchart TD\\\\n A --> B", {"no_sandbox": True})

        self.assertEqual(
            observed["puppeteer"]["args"],
            ["--no-sandbox", "--disable-setuid-sandbox"],
        )
        self.assertIn("-p", observed["args"])

    def test_sandbox_failure_suggests_explicit_opt_in(self):
        class Result:
            returncode = 1
            stdout = ""
            stderr = "No usable sandbox! Failed to launch the browser process."
        with patch("tingledoculate.kennel.shutil.which", return_value="/usr/bin/mmdc"), patch(
            "tingledoculate.kennel.subprocess.run", return_value=Result()
        ):
            rendered = render_markdown(
                make_markdown_parser(),
                """|\x60\x60\x60mermaid
graph TD
 A-->B
|\x60\x60\x60""",
            )
        rendered_text = html.unescape(rendered)
        self.assertIn("[mermaid].no_sandbox = true", rendered_text)
        self.assertIn("disables Chromium's browser sandbox", rendered_text)

    def test_missing_cli_produces_actionable_page_error(self):
        with patch("tingledoculate.kennel.shutil.which", return_value=None):
            rendered = render_markdown(
                make_markdown_parser(),
                "|\\u0060\\u0060\\u0060mermaid\\ngraph TD\\n A-->B\\n|\\u0060\\u0060\\u0060",
            )
        self.assertIn("require the Mermaid CLI", rendered)
        self.assertIn("graph TD", rendered)

    def test_cli_failure_is_reported_with_source(self):
        class Result:
            returncode = 1
            stdout = ""
            stderr = "Parse error on line 2"
        with patch("tingledoculate.kennel.shutil.which", return_value="/usr/bin/mmdc"), patch(
            "tingledoculate.kennel.subprocess.run", return_value=Result()
        ):
            rendered = render_markdown(
                make_markdown_parser(),
                "|\\u0060\\u0060\\u0060mermaid\\ngraph TD\\n A-->B\\n|\\u0060\\u0060\\u0060",
            )
        self.assertIn("Parse error on line 2", rendered)
        self.assertIn("graph TD", rendered)

    def test_non_mermaid_kennel_remains_escaped_source(self):
        rendered = render_markdown(
            make_markdown_parser(),
            "|\\u0060\\u0060\\u0060unknown\\n<unsafe>\\n|\\u0060\\u0060\\u0060",
        )
        self.assertIn("&lt;unsafe&gt;", rendered)

    def test_svg_sanitizer_removes_external_resources(self):
        svg = '<svg xmlns="http://www.w3.org/2000/svg"><image href="https://evil.test/a.png"/><path d="M0 0" style="fill:url(https://evil.test/x)"/></svg>'
        with patch("tingledoculate.kennel.shutil.which", return_value="/usr/bin/mmdc"), patch(
            "tingledoculate.kennel.subprocess.run"
        ) as run:
            def fake_run(args, **kwargs):
                Path(args[args.index("-o") + 1]).write_text(svg, encoding="utf-8")
                class Result:
                    returncode = 0
                    stdout = ""
                    stderr = ""
                return Result()
            run.side_effect = fake_run
            output = render_mermaid("flowchart LR\\n A --> B")
        self.assertNotIn("evil.test", output)
        self.assertNotIn("<image", output)


if __name__ == "__main__":
    unittest.main()
