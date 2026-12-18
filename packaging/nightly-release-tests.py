#!/usr/bin/env python3
"""Release-workflow contract after the ArtCraft nightly signer was removed.

WulfeniteCAD does not ship nightly.yml, nightly-sign.yml, nightly-dispatch.yml,
or the nightly signing policy. Signed releases bind the `release` environment
from the local release.yml and do not call the shared suite release workflows.
"""
from pathlib import Path
import re
import unittest

ROOT = Path(__file__).resolve().parents[1]
WORKFLOWS = ROOT / ".github/workflows"
ABSENT = (
    ".github/workflows/nightly.yml",
    ".github/workflows/nightly-sign.yml",
    ".github/workflows/nightly-dispatch.yml",
    ".github/nightly-signing-policy.json",
    ".github/nightly-linux-signing-key.asc",
)
SHARED = "storytold/craft-common-actions/.github/workflows/"
SHARED_RELEASE = re.compile(
    r"storytold/craft-common-actions/\.github/workflows/(?:nightly-)?release\.ya?ml@",
    re.IGNORECASE,
)
RELEASE_QUOTE = {"release", "refs/heads/release", ""}


def app_workflows():
    return {path.name: path.read_text() for path in sorted(WORKFLOWS.glob("*.y*ml"))}


WORKFLOW_KEY = re.compile(r'''("(?:[^"\\]|\\.)*"|'(?:[^']|'')*'|[^\s'"#{}\[\],:&*!|>%@`?-][^:#,{}]*?|-[^\s:#][^:#,{}]*?)\s*:(?:\s+(.*))?$''')


def _workflow_key(text):
    if text.startswith('"'):
        return None if "\\" in text else text[1:-1]
    if text.startswith("'"):
        return text[1:-1].replace("''", "'")
    return text


def _workflow_value(text):
    """A one-line scalar value without its comment and quotes; None when escaped or unterminated."""
    text = text.strip()
    if text.startswith('"'):
        quoted = re.match(r'"((?:[^"\\]|\\.)*)"\s*(?:#.*)?$', text)
        return None if quoted is None or "\\" in quoted.group(1) else quoted.group(1)
    if text.startswith("'"):
        quoted = re.match(r"'((?:[^']|'')*)'\s*(?:#.*)?$", text)
        return None if quoted is None else quoted.group(1).replace("''", "'")
    return re.split(r"\s+#", text, maxsplit=1)[0].strip()


def _strip_comment(text):
    """(text without its comment, unterminated) using a quote-aware scan.

    As in YAML, a quote opens a quoted scalar only where a scalar starts (line start or after
    `:`, `-`, `,`, `{` or `[`), and a `#` starts a comment only outside quotes, at the start or
    after whitespace.
    """
    quote, index = None, 0
    while index < len(text):
        char = text[index]
        if quote == '"':
            if char == "\\":
                index += 2
                continue
            if char == '"':
                quote = None
        elif quote == "'":
            if char == "'":
                if text[index + 1:index + 2] == "'":
                    index += 2
                    continue
                quote = None
        elif char in "\"'" and text[:index].rstrip()[-1:] in ("", ":", "-", ",", "{", "["):
            quote = char
        elif char == "#" and (index == 0 or text[index - 1] in " \t"):
            return text[:index].rstrip(), False
        index += 1
    return text.rstrip(), quote is not None


FLOW_QUOTED = re.compile(r"\"(?:[^\"\\]|\\.)*\"|'(?:[^']|'')*'")
FLOW_FORBIDDEN_KEYS = {"environment", "uses"}


def workflow_entries(source):
    """Every mapping entry in a workflow, plus the YAML forms this reader refuses.

    A narrow reader, not a YAML parser (none ships with the runner's Python). Each entry is
    (line, key, value, multiline): plain, single- and double-quoted keys and one-line values in
    block and simple one-line flow mappings. Block scalar bodies are skipped, and an entry whose
    value is a block scalar or continues on the next lines is marked multiline. It refuses whatever
    could hide a key from it: escaped double-quoted keys, explicit `?` keys, merge keys, anchors,
    aliases, tags, tab indentation and nested or multi-line flow.
    """
    lines = source.splitlines()
    entries, refused, block = [], [], None

    def continues(index, indent):
        for follow in lines[index + 1:]:
            stripped = follow.strip()
            if not stripped or stripped.startswith("#"):
                continue
            deeper = len(follow) - len(follow.lstrip(" ")) > indent
            return deeper and not stripped.startswith("- ") and WORKFLOW_KEY.match(stripped) is None
        return False

    for index, raw in enumerate(lines):
        number = index + 1
        stripped = raw.strip()
        indent = len(raw) - len(raw.lstrip(" "))
        if block is not None:
            if not stripped or indent > block:
                continue
            block = None
        if not stripped or stripped.startswith("#"):
            continue
        if "\t" in raw[:indent + 1]:
            refused.append(f"line {number}: tab indentation"); continue
        body, unterminated = _strip_comment(stripped)
        if unterminated:
            refused.append(f"line {number}: unterminated or multi-line quoted scalar"); continue
        if not body:
            continue
        while body.startswith("- "):
            body = body[2:].lstrip()
        if body == "?" or body.startswith("? "):
            refused.append(f"line {number}: explicit key"); continue
        match = WORKFLOW_KEY.match(body)
        value = body
        if match is not None:
            key, value = _workflow_key(match.group(1)), match.group(2) or ""
            if key is None:
                refused.append(f"line {number}: escaped double-quoted key"); continue
            if key == "<<":
                refused.append(f"line {number}: merge key"); continue
        plain = re.sub(r"\$\{\{.*?\}\}", "", value).strip()
        bare = re.sub(r"\"(?:[^\"\\]|\\.)*\"|'(?:[^']|'')*'", "''", plain)
        if re.match(r"[&*!]", plain):
            refused.append(f"line {number}: anchor, alias or tag")
        is_block = re.fullmatch(r"[|>][0-9+-]*", plain) is not None
        if match is not None:
            entries.append((number, key, _workflow_value(value),
                            is_block or ((value == "" or not is_block) and continues(index, indent))))
        if "{" in bare and bare != "{}":
            masked = re.fullmatch(r"\{([^{}\[\]]*)\}", FLOW_QUOTED.sub("''", value.strip()))
            flow = re.fullmatch(r"\{([^{}\[\]]*)\}", value.strip())
            if any(set(scalar[1:-1]) & set("#{}[],") for scalar in FLOW_QUOTED.findall(value)):
                refused.append(f"line {number}: flow mapping quoted scalar with # or flow punctuation")
            elif masked is None or flow is None:
                refused.append(f"line {number}: nested or multi-line flow mapping")
            else:
                # The masked text only proves the shape: a quoted key ("uses", 'environment') keeps
                # its identity, so the entries are read from the original mapping text, never ''.
                for item in flow.group(1).split(","):
                    entry = WORKFLOW_KEY.match(item.strip())
                    key = _workflow_key(entry.group(1)) if entry else None
                    if key is None:
                        refused.append(f"line {number}: unreadable flow mapping entry")
                    elif key in FLOW_FORBIDDEN_KEYS:
                        refused.append(f"line {number}: {key} in a flow mapping (must be block style)")
                    else:
                        entries.append((number, key, _workflow_value(entry.group(2) or ""), False))
        if match is not None and is_block:
            block = indent
    return entries, refused


def release_environment(value):
    """True when a release.yml environment entry names only the `release` environment."""
    if value == "release":
        return True
    if not isinstance(value, str) or not (value.startswith("${{") and value.endswith("}}")):
        return False
    quoted = [left or right for left, right in re.findall(r"'([^']*)'|\"([^\"]*)\"", value)]
    return "release" in quoted and all(item in RELEASE_QUOTE for item in quoted)


def trust_closure_problems(workflows):
    """Problems in the local release trust boundary. Empty when the tree is safe.

    release.yml may bind the `release` environment. Every other environment
    binding is refused, as is any call to a shared suite release workflow.
    Keys come from workflow_entries(), never a regex over the raw text.
    """
    problems = []
    for name, source in workflows.items():
        entries, refused = workflow_entries(source)
        problems.extend(f"{name} uses YAML the scan cannot read ({reason})" for reason in refused)
        for number, key, value, multiline in entries:
            if key == "environment":
                if name != "release.yml" or multiline or not release_environment(value):
                    problems.append(f"{name} binds an environment directly (line {number})")
                continue
            if key != "uses":
                continue
            if value is None or multiline:
                problems.append(f"{name} has a uses value the scan cannot read (line {number})")
                continue
            if SHARED_RELEASE.search(value):
                problems.append(f"{name} calls a shared release workflow (line {number})")
            elif re.search(r"craft-common-actions", value, re.IGNORECASE) and re.search(
                r"workflows/(?:nightly-)?release\.ya?ml", value, re.IGNORECASE
            ):
                problems.append(f"{name} has an unrecognised shared release caller (line {number})")
    return problems


class ReleaseWorkflowContract(unittest.TestCase):
    def test_artcraft_nightly_workflows_stay_absent(self):
        for relative in ABSENT:
            with self.subTest(path=relative):
                self.assertFalse((ROOT / relative).exists(), relative)

    def test_release_workflow_binds_only_the_release_environment(self):
        source = (WORKFLOWS / "release.yml").read_text()
        entries, refused = workflow_entries(source)
        self.assertEqual(refused, [])
        bound = [value for _, key, value, _ in entries if key == "environment"]
        self.assertGreaterEqual(len(bound), 1)
        self.assertTrue(all(release_environment(value) for value in bound), bound)

    def test_trust_closure_scan_passes_on_this_tree(self):
        self.assertEqual(trust_closure_problems(app_workflows()), [])

    def test_trust_closure_scan_refuses_each_route_into_an_environment(self):
        tree = app_workflows()
        bad = {
            "a workflow binds an environment": {**tree, "extra.yml": "jobs:\n  x:\n    runs-on: ubuntu-latest\n    environment: release\n"},
            "a double-quoted environment key": {**tree, "extra.yml": 'jobs:\n  x:\n    runs-on: ubuntu-latest\n    "environment": release\n'},
            "a single-quoted environment key": {**tree, "extra.yml": "jobs:\n  x:\n    runs-on: ubuntu-latest\n    'environment' : release\n"},
            "an environment mapping": {**tree, "extra.yml": "jobs:\n  x:\n    runs-on: ubuntu-latest\n    environment:\n      name: release\n"},
            "an environment in a flow mapping": {**tree, "extra.yml": "jobs:\n  x: {runs-on: ubuntu-latest, environment: release}\n"},
            "an escaped key": {**tree, "extra.yml": 'jobs:\n  x:\n    runs-on: ubuntu-latest\n    "environ\\u006dent": release\n'},
            "a merge key": {**tree, "extra.yml": "base: &b\n  runs-on: ubuntu-latest\njobs:\n  x:\n    <<: *b\n"},
            "an explicit key": {**tree, "extra.yml": "jobs:\n  x:\n    ? environment\n    : release\n"},
            "a nested flow mapping": {**tree, "extra.yml": "jobs:\n  x: {steps: [{run: a}]}\n"},
            "a double-quoted uses key copying the signer": {**tree, "extra.yml": 'jobs:\n  x:\n    "uses": ' + SHARED + "nightly-release.yml@" + "a" * 40 + "\n"},
            "a single-quoted uses key": {**tree, "extra.yml": "jobs:\n  x:\n    'uses': " + SHARED + "nightly-release.yml@" + "a" * 40 + "\n"},
            "a quoted uses value": {**tree, "extra.yml": 'jobs:\n  x:\n    uses: "' + SHARED + "nightly-release.yml@" + "a" * 40 + '"\n'},
            "uses in a flow mapping": {**tree, "extra.yml": "jobs:\n  x: {uses: " + SHARED + "nightly-release.yml@" + "a" * 40 + "}\n"},
            "a differently cased owner": {**tree, "extra.yml": "jobs:\n  x:\n    uses: Storytold/Craft-Common-Actions/.github/workflows/nightly-release.yml@" + "a" * 40 + "\n"},
            "a folded uses value": {**tree, "extra.yml": "jobs:\n  x:\n    uses: >-\n      " + SHARED + "nightly-release.yml@" + "a" * 40 + "\n"},
            "a continued uses value": {**tree, "extra.yml": "jobs:\n  x:\n    uses: " + SHARED + "\n      nightly-release.yml@" + "a" * 40 + "\n"},
            "a second shared nightly caller on release.yml": {**tree, "release.yml": tree["release.yml"] + "  again:\n    \"uses\": " + SHARED + "nightly-release.yml@" + "a" * 40 + "\n"},
            "a hash inside a quoted flow scalar": {**tree, "extra.yml": 'jobs:\n  x: {name: "a} # b", runs-on: ubuntu-latest, environment: release, steps: []}\n'},
            "a single-quoted hash in a flow scalar": {**tree, "extra.yml": "jobs:\n  x: {name: 'a # b', runs-on: ubuntu-latest}\n"},
            "a comma inside a quoted flow scalar": {**tree, "extra.yml": 'jobs:\n  x: {name: "a, environment: release", runs-on: ubuntu-latest}\n'},
            "a bracket inside a quoted flow scalar": {**tree, "extra.yml": 'jobs:\n  x: {name: "[a]", runs-on: ubuntu-latest}\n'},
            "an unterminated quote": {**tree, "extra.yml": 'jobs:\n  x:\n    name: "a\n      b"\n    runs-on: ubuntu-latest\n'},
            "environment in any flow mapping": {**tree, "extra.yml": "jobs:\n  x:\n    runs-on: ubuntu-latest\n    with: {environment: release}\n"},
            "a double-quoted environment key in a flow mapping": {**tree, "extra.yml": 'jobs:\n  x:\n    runs-on: ubuntu-latest\n    with: {"environment": release}\n'},
            "a single-quoted environment key in a flow mapping": {**tree, "extra.yml": "jobs:\n  x:\n    runs-on: ubuntu-latest\n    with: {'environment': release}\n"},
            "a double-quoted uses key in a flow mapping": {**tree, "extra.yml": 'jobs:\n  x: {"uses": ' + SHARED + "nightly-release.yml@" + "a" * 40 + "}\n"},
            "uses in any flow mapping": {**tree, "extra.yml": "jobs:\n  x:\n    steps:\n      - {uses: actions/checkout@v4}\n"},
            "another caller of the signer": {**tree, "extra.yml": "jobs:\n  x:\n    uses: " + SHARED + "nightly-release.yml@" + "a" * 40 + "\n"},
            "a shared nightly caller on a tag ref": {**tree, "extra.yml": "jobs:\n  x:\n    uses: " + SHARED + "nightly-release.yml@v1\n"},
            "a new stable release caller": {**tree, "extra.yml": "jobs:\n  x:\n    uses: " + SHARED + "release.yml@main\n"},
            "a shared stable caller on a tag ref": {**tree, "extra.yml": "jobs:\n  x:\n    uses: " + SHARED + "release.yml@v1\n"},
            "release.yml names another environment": {**tree, "release.yml": tree["release.yml"].replace("    environment: release\n", "    environment: production\n", 1)},
        }
        for label, workflows in bad.items():
            with self.subTest(case=label):
                self.assertTrue(trust_closure_problems(workflows), label)

    def test_quoted_keys_in_a_flow_mapping_are_read_not_masked(self):
        entries, refused = workflow_entries('jobs:\n  x: {runs-on: ubuntu-latest, "name": build}\n')
        self.assertEqual(refused, [])
        self.assertIn((2, "name", "build", False), entries, "a quoted key keeps its identity")
        self.assertIn((2, "runs-on", "ubuntu-latest", False), entries)
        _, refused = workflow_entries("jobs:\n  x: {runs-on: ubuntu-latest, 'environment': release}\n")
        self.assertEqual(refused, ["line 2: environment in a flow mapping (must be block style)"])


if __name__ == "__main__":
    unittest.main(verbosity=2)
