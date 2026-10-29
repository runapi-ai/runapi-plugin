#!/usr/bin/env python3
"""Validate the RunAPI OAuth plugin in source, staged releases, and public CI."""

import argparse
import hashlib
import json
import math
from pathlib import Path
import re
import sys
import xml.etree.ElementTree as ET


COMMON_FIELDS = {
    "name", "version", "description", "author", "homepage", "repository",
    "license", "keywords", "mcpServers",
}
MCP_CONFIG = {
    "mcpServers": {
        "runapi": {"type": "http", "url": "https://mcp.runapi.ai/mcp"},
    },
}
LICENSE_HASH = "e3500955933b9c6a71b6711c1d226514af891a77d98028acd14fc9cab4c5795d"
SVG_NS = "{http://www.w3.org/2000/svg}"


class InvalidPlugin(ValueError):
    pass


def require(condition, message):
    if not condition:
        raise InvalidPlugin(message)


def read_file(root, relative):
    path = root / relative
    require(path.is_file(), f"{relative}: required file missing")
    require(not path.is_symlink(), f"{relative}: symlinks are not supported")
    return path.read_text(encoding="utf-8")


def unique_object(pairs):
    result = {}
    for key, value in pairs:
        require(key not in result, "JSON contains a duplicate object key")
        result[key] = value
    return result


def read_json(root, relative):
    try:
        return json.loads(
            read_file(root, relative),
            object_pairs_hook=unique_object,
            parse_constant=lambda value: invalid_json_constant(),
        )
    except json.JSONDecodeError as error:
        raise InvalidPlugin(f"{relative}: invalid JSON") from error


def invalid_json_constant():
    raise InvalidPlugin("JSON contains a non-finite number")


def validate_manifest(root, relative, cursor=False):
    manifest = read_json(root, relative)
    fields = COMMON_FIELDS | ({"logo"} if cursor else set())
    require(isinstance(manifest, dict) and set(manifest) == fields,
            f"{relative}: missing or unknown manifest fields")
    expected = {
        "name": "runapi",
        "author": {"name": "RunAPI", "email": "contact@runapi.ai"},
        "homepage": "https://runapi.ai",
        "repository": "https://github.com/runapi-ai/runapi-plugin",
        "license": "Apache-2.0",
        "mcpServers": "./.mcp.json",
    }
    if cursor:
        expected["logo"] = "assets/logo.svg"
    for key, value in expected.items():
        require(manifest[key] == value, f"{relative}: invalid {key}")
    version = manifest["version"]
    require(isinstance(version, str) and re.fullmatch(
        r"(0|[1-9][0-9]*)\.(0|[1-9][0-9]*)\.(0|[1-9][0-9]*)", version),
        f"{relative}: version must be a stable semantic version")
    description = manifest["description"]
    require(isinstance(description, str) and description.strip() == description
            and 0 < len(description) <= 1024 and "\n" not in description,
            f"{relative}: description must be a nonempty single line")
    keywords = manifest["keywords"]
    require(isinstance(keywords, list) and len(keywords) > 0
            and all(isinstance(word, str) and re.fullmatch(r"[a-z0-9-]+", word)
                    for word in keywords), f"{relative}: invalid keywords")
    require(len(keywords) == len(set(keywords)), f"{relative}: duplicate keywords")
    return manifest


def validate_skill(root):
    text = read_file(root, "skills/runapi/SKILL.md")
    match = re.fullmatch(r"---\nname: runapi\ndescription: ([^\n]+)\n---\n(.+)",
                         text, re.DOTALL)
    require(match is not None, "SKILL.md: expected name and description frontmatter")
    description, body = match.groups()
    require(0 < len(description.strip()) <= 1024
            and not any(character in description for character in "<>"),
            "SKILL.md: invalid description")
    require(body.lstrip().startswith("# RunAPI\n"), "SKILL.md: missing skill body")
    for term in ("OAuth", "list_models", "get_model_info", "check_pricing",
                 "check_balance", "create_task", "get_task", "authorization"):
        require(term in body, f"SKILL.md: missing {term} workflow")


def number(value):
    try:
        parsed = float(value)
    except (TypeError, ValueError) as error:
        raise InvalidPlugin("logo.svg: invalid geometry") from error
    require(math.isfinite(parsed), "logo.svg: geometry must be finite")
    return parsed


def validate_logo(root):
    text = read_file(root, "assets/logo.svg")
    require("<!" not in text, "logo.svg: declarations are not supported")
    try:
        svg = ET.fromstring(text)
    except ET.ParseError as error:
        raise InvalidPlugin("logo.svg: invalid SVG") from error
    require(svg.tag == SVG_NS + "svg", "logo.svg: expected an SVG root")
    require(set(svg.attrib) == {"width", "height", "viewBox"},
            "logo.svg: expected explicit dimensions and viewBox")
    width, height = number(svg.get("width")), number(svg.get("height"))
    require(width > 0 and width == height, "logo.svg: dimensions must be square")
    view_box = svg.get("viewBox").split()
    require(len(view_box) == 4, "logo.svg: invalid viewBox")
    x, y, box_width, box_height = map(number, view_box)
    require(box_width > 0 and box_width == box_height,
            "logo.svg: viewBox must be square")
    children = list(svg)
    require(len(children) >= 2 and children[0].tag == SVG_NS + "rect",
            "logo.svg: missing background rectangle")
    background = children[0]
    require(set(background.attrib) <= {"x", "y", "width", "height", "rx", "fill"},
            "logo.svg: unsupported background attributes")
    require(number(background.get("x", "0")) == x
            and number(background.get("y", "0")) == y
            and number(background.get("width")) == box_width
            and number(background.get("height")) == box_height,
            "logo.svg: background must cover the viewBox")
    require(re.fullmatch(r"#[0-9a-fA-F]{6}|#[0-9a-fA-F]{3}",
                         background.get("fill", "")) is not None,
            "logo.svg: background must have an opaque color")
    for element in svg.iter():
        require(element.tag in {SVG_NS + "svg", SVG_NS + "rect", SVG_NS + "path"},
                "logo.svg: unsupported SVG element")
        require(all(not key.lower().startswith("on")
                    and key not in {"href", "style"} and ":" not in key
                    and "url(" not in value.lower()
                    for key, value in element.attrib.items()),
                "logo.svg: active or external content is not supported")


def validate(root):
    require(root.is_dir(), "plugin directory does not exist")
    require(not any(path.is_symlink() for path in root.rglob("*")),
            "plugin files and directories must not be symlinks")
    cursor = validate_manifest(root, ".cursor-plugin/plugin.json", cursor=True)
    claude = validate_manifest(root, ".claude-plugin/plugin.json")
    require(all(cursor[key] == claude[key] for key in COMMON_FIELDS),
            "plugin manifests must have matching metadata and versions")
    require(read_json(root, ".mcp.json") == MCP_CONFIG,
            ".mcp.json: expected only the RunAPI HTTP OAuth URL, without extra configuration")
    validate_skill(root)
    license_text = read_file(root, "LICENSE")
    require(hashlib.sha256(" ".join(license_text.split()).encode()).hexdigest()
            == LICENSE_HASH, "LICENSE: expected the full Apache License 2.0 text")
    readme = read_file(root, "README.md")
    for term in ("OAuth", "list_models", "https://runapi.ai/privacy",
                 "https://runapi.ai/terms", "free", "paid credits"):
        require(term in readme, f"README.md: missing {term} disclosure")
    validate_logo(root)
    return cursor["version"]


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("path", nargs="?", type=Path,
                        default=Path(__file__).resolve().parent.parent,
                        help="plugin directory, defaults to this script's plugin")
    args = parser.parse_args()
    try:
        version = validate(args.path)
    except (InvalidPlugin, OSError, UnicodeError) as error:
        print(f"RunAPI plugin validation failed: {error}", file=sys.stderr)
        return 1
    print(f"RunAPI plugin validation passed (version {version})")
    return 0


if __name__ == "__main__":
    sys.exit(main())
