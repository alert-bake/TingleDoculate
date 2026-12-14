from __future__ import annotations

from html import escape
import json
import re
import shutil
import subprocess
import tempfile
from pathlib import Path

import nh3


# Mermaid's own renderer handles diagram parsing and layout. Keep the generated
# SVG passive: no foreignObject, links, scripts, event handlers, or external refs.
_SVG_TAGS = {
    "svg", "g", "path", "rect", "polygon", "polyline", "line", "circle",
    "ellipse", "text", "tspan", "defs", "marker", "clipPath", "mask",
    "linearGradient", "radialGradient", "stop", "title", "desc", "style",
}
_SVG_ATTRIBUTES = {
    "*": {
        "class", "id", "d", "fill", "fill-rule", "fill-opacity", "stroke",
        "stroke-width", "stroke-dasharray", "stroke-dashoffset", "stroke-linecap",
        "stroke-linejoin", "stroke-opacity", "opacity", "transform", "x", "y",
        "x1", "y1", "x2", "y2", "cx", "cy", "r", "rx", "ry", "width",
        "height", "points", "viewBox", "xmlns", "role", "aria-label",
        "font-size", "font-family", "font-weight", "font-style", "text-anchor",
        "dominant-baseline", "marker-end", "marker-start", "markerWidth",
        "markerHeight", "refX", "refY", "orient", "markerUnits",
        "preserveAspectRatio", "offset", "stop-color", "stop-opacity",
        "clip-path", "mask", "gradientUnits", "gradientTransform",
    }
}


def _sanitize_svg(svg: str) -> str:
    """Allow passive SVG primitives and remove unsafe or unsupported markup."""
    # The CLI is run with Mermaid's strict security mode and HTML labels disabled.
    # Also strip CSS resource loads before passing the document through nh3.
    svg = re.sub(r"@import\s+[^;]+;?", "", svg, flags=re.IGNORECASE)
    svg = re.sub(
        r"url\(\s*(?!#)[^)]+\)",
        "none",
        svg,
        flags=re.IGNORECASE,
    )
    svg = re.sub(r"expression\s*\([^)]*\)", "none", svg, flags=re.IGNORECASE)
    cleaned = nh3.clean(
        svg,
        tags=_SVG_TAGS,
        attributes=_SVG_ATTRIBUTES,
        clean_content_tags={"script"},
        strip_comments=True,
        link_rel=None,
    )
    if "<svg" not in cleaned:
        raise ValueError("Mermaid CLI produced SVG that failed sanitization.")
    return cleaned


def render_mermaid(source: str, config: dict | None = None) -> str:
    """Render any diagram supported by the installed Mermaid CLI to static SVG."""
    settings = config or {}
    command = str(settings.get("command", "mmdc"))
    executable = shutil.which(command)
    if executable is None:
        raise RuntimeError(
            "Mermaid diagrams require the Mermaid CLI. Install "
            "@mermaid-js/mermaid-cli and make its 'mmdc' executable available "
            "on PATH, or set [mermaid].command to its executable path."
        )

    try:
        timeout = max(1, min(300, int(settings.get("timeout", 60))))
    except (TypeError, ValueError):
        timeout = 60

    mermaid_config = {
        "securityLevel": "strict",
        "startOnLoad": False,
        "htmlLabels": False,
        "flowchart": {"htmlLabels": False},
    }

    with tempfile.TemporaryDirectory(prefix="tingledoculate-mermaid-") as temporary:
        directory = Path(temporary)
        input_path = directory / "diagram.mmd"
        output_path = directory / "diagram.svg"
        config_path = directory / "mermaid-config.json"
        puppeteer_config_path = directory / "puppeteer-config.json"
        input_path.write_text(source, encoding="utf-8")
        config_path.write_text(
            json.dumps(mermaid_config, separators=(",", ":")),
            encoding="utf-8",
        )
        args = [
            executable,
            "-i", str(input_path),
            "-o", str(output_path),
            "-c", str(config_path),
            "-b", "transparent",
        ]
        if settings.get("no_sandbox", False):
            # Only opt into this for trusted diagrams in an isolated build
            # environment. Chromium's sandbox is a security boundary.
            puppeteer_config_path.write_text(
                json.dumps(
                    {"args": ["--no-sandbox", "--disable-setuid-sandbox"]},
                    separators=(",", ":"),
                ),
                encoding="utf-8",
            )
            args.extend(["-p", str(puppeteer_config_path)])
        try:
            result = subprocess.run(
                args,
                capture_output=True,
                text=True,
                timeout=timeout,
                check=False,
            )
        except subprocess.TimeoutExpired as error:
            raise RuntimeError(
                f"Mermaid rendering exceeded the {timeout}-second timeout."
            ) from error
        except OSError as error:
            raise RuntimeError(f"Could not start Mermaid CLI: {error}") from error

        if result.returncode != 0:
            detail = (result.stderr or result.stdout or "No diagnostic output.").strip()
            detail = detail[-2000:]
            if "No usable sandbox" in detail or "Failed to launch the browser process" in detail:
                detail += (
                    "\\nChromium could not initialize its sandbox. If this is a trusted, "
                    "isolated documentation build, set [mermaid].no_sandbox = true. "
                    "This disables Chromium's browser sandbox and should not be used "
                    "when rendering untrusted diagrams."
                )
            raise RuntimeError(f"Mermaid CLI failed (exit {result.returncode}): {detail}")
        if not output_path.is_file():
            raise RuntimeError("Mermaid CLI exited successfully but produced no SVG.")
        return _sanitize_svg(output_path.read_text(encoding="utf-8"))


def render_kennel(info: str, source: str, mermaid_config: dict | None = None) -> str:
    language = info.strip().split(maxsplit=1)[0].lower() if info.strip() else ""
    if language != "mermaid":
        return (
            '<pre class="kennel-unsupported"><code>'
            + escape(source)
            + "</code></pre>"
        )
    try:
        svg = render_mermaid(source, mermaid_config)
        return '<figure class="kennel kennel-mermaid">' + svg + "</figure>"
    except (ValueError, RuntimeError) as error:
        return (
            '<div class="kennel-error"><strong>Mermaid kennel:</strong> '
            + escape(str(error))
            + '<pre><code>'
            + escape(source)
            + "</code></pre></div>"
        )
