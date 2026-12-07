#!/usr/bin/env python3
"""Validate the team source and, optionally, the matching OpenBot import ZIP."""

import argparse
import json
import posixpath
import re
import stat
import sys
import unicodedata
from pathlib import Path, PurePosixPath
from urllib.parse import unquote, urlsplit
from zipfile import BadZipFile, ZipFile

import yaml
from markdown_it import MarkdownIt

sys.dont_write_bytecode = True
from build_openbot_zip import REQUIRED_FILES, ROOT, checked_mode, collect_files, excluded


MANIFEST = "openbot-import.json"
OPENBOT = "https://github.com/nightly-labs/openbot"
REPOSITORY = "https://github.com/abanach-com/openbot-hotpath-rust-port-team"
AGENT_KEYS = ("lead", "profiler", "purity", "kernel", "parity", "bench", "packager")
QA_FILES = {
    ".github/workflows/validate.yml",
    "scripts/qa-requirements.txt",
    "scripts/validate_team.py",
}
PILOT_FILES = {
    "examples/pilot/README.md",
    "examples/pilot/host_app.py",
    "examples/pilot/run.py",
    "examples/pilot/rust_kernels/Cargo.toml",
    "examples/pilot/rust_kernels/Cargo.lock",
    "examples/pilot/rust_kernels/src/lib.rs",
}
DESCRIPTION_END = "Read imported/AGENTS.md before your first task."
SLUG = re.compile(r"[a-z0-9](?:[a-z0-9-]{0,62}[a-z0-9])?")
CALLSIGN = re.compile(r"[A-Z][A-Za-z'-]*(?: [A-Z][A-Za-z'-]*)*")
MARKDOWN = MarkdownIt().enable("table")
SENSITIVE_PATTERNS = {
    "private key material": r"-----BEGIN (?:[A-Z0-9]+ )*PRIVATE KEY(?: BLOCK)?-----",
    "provider token": r"(?<!\w)(?:gh[pousr]_[A-Za-z0-9]{30,}|github_pat_[A-Za-z0-9_]{40,}|xox[baprs]-[A-Za-z0-9-]{10,}|(?:AKIA|ASIA)[A-Z0-9]{16}|sk-(?:proj-)?[A-Za-z0-9_-]{20,}|AIza[A-Za-z0-9_-]{35}|npm_[A-Za-z0-9]{30,})(?!\w)",
    "assigned credential": r"(?im)\b(?:[\w-]*(?:api[_-]?key|token|password|secret|client[_-]?secret))['\"]?\s*[:=]\s*(?:['\"][^'\"\r\n]{8,}['\"]|[A-Za-z0-9_+./=-]{12,}(?=\s|$))",
    "embedded URL credentials": r"[a-z][a-z0-9+.-]*://[^/\s:@]+:[^/\s@]+@",
    "email address": r"(?i)\b[\w.%+-]+@[\w.-]+\.[a-z]{2,}\b",
    "phone number": r"(?<!\w)(?:\+\d{1,3}[ .-]?\d{2,4}[ .-]\d{3,4}[ .-]\d{3,4}|\(\d{3}\) \d{3}-\d{4}|\d{3}[- ]\d{3}[- ]\d{4})(?!\w)",
    "local machine path": r"(?i)(?:\b[A-Z]:[\\/](?![\\/])|(?<![\w/])/(?:Users/|home/|root/|private/var/|mnt/[a-z]/|tmp/)|file:[/]{2}|\\{2}[\w.-]+\\+[\w.$-]+)",
}


def require(condition, message):
    if not condition:
        raise ValueError(message)


def bounded(value, maximum, field):
    require(
        isinstance(value, str) and value.strip() and len(value.encode("utf-16-le")) <= 2 * maximum,
        f"{field} must have 1–{maximum} UTF-16 code units",
    )
    return value


def distinct(value, seen, field):
    require(value not in seen, f"duplicate {field}")
    seen.add(value)


def unique_object(pairs):
    result = {}
    for key, value in pairs:
        require(key not in result, "duplicate JSON object key")
        result[key] = value
    return result


def reject_constant(_value):
    raise ValueError("non-standard JSON constant")


class UniqueYamlLoader(yaml.SafeLoader):
    """Reject duplicate YAML mapping keys."""

    def construct_mapping(self, node, deep=False):
        require(all(isinstance(key, yaml.ScalarNode) for key, _ in node.value), "expected scalar YAML keys")
        require(len({key.value for key, _ in node.value}) == len(node.value), "duplicate YAML mapping key")
        return super().construct_mapping(node, deep=deep)


def source_data():
    # The Git database and the generated archive directory are outside the source package.
    def walk(directory):
        for path in directory.iterdir():
            if directory == ROOT and path.name in {".git", "dist"}:
                require(stat.S_ISDIR(checked_mode(path)), f"expected a directory: {path.name}")
                continue
            relative = path.relative_to(ROOT).as_posix()
            require(not excluded(path.name), f"forbidden source path: {relative}")
            mode = checked_mode(path)
            if stat.S_ISDIR(mode):
                yield from walk(path)
            else:
                require(stat.S_ISREG(mode), f"expected a regular file: {relative}")
                yield relative

    actual = set(walk(ROOT))
    files = collect_files()
    require(actual == files.keys(), f"source paths outside the package: {', '.join(sorted(actual - files.keys()))}")
    return {name: path.read_bytes() for name, path in files.items()}


def scan_text(files):
    text = {}
    for name, data in files.items():
        try:
            body = data.decode("utf-8")
        except UnicodeDecodeError:
            raise ValueError(f"expected UTF-8 text: {name}") from None
        require("\x00" not in body, f"unexpected binary data: {name}")
        for label, pattern in SENSITIVE_PATTERNS.items():
            match = re.search(pattern, body)
            if match:
                line = body.count("\n", 0, match.start()) + 1
                raise ValueError(f"possible {label} in {name}:{line}")
        text[name] = body
    return text


def check_memories(record, limit, label):
    memories = record.get("memories", [])
    require(isinstance(memories, list) and len(memories) <= limit, f"invalid {label} memory list")
    for value in memories:
        bounded(value, 500, f"{label} memory")


def check_skill(path, slug, files, text):
    skill = f"{path}/SKILL.md"
    lines = text.get(skill, "").splitlines()
    require(lines and lines[0] == "---" and "---" in lines[1:], f"missing YAML frontmatter: {skill}")
    end = lines.index("---", 1)
    frontmatter = yaml.load("\n".join(lines[1:end]), Loader=UniqueYamlLoader)
    require(isinstance(frontmatter, dict) and frontmatter.get("name") == slug, f"skill name must equal its slug: {skill}")
    bounded(frontmatter.get("description"), 1024, f"{skill} description")
    require(any(line.strip() for line in lines[end + 1:]), f"skill body is empty: {skill}")
    bundle = [data for name, data in files.items() if name.startswith(f"{path}/")]
    require(
        len(bundle) <= 200 and sum(map(len, bundle)) <= 10 * 1024 * 1024,
        f"skill exceeds the OpenBot file or expanded size limit: {skill}",
    )


def check_manifest(manifest, files, text):
    require(
        isinstance(manifest, dict)
        and manifest.get("format") == "openbot-agent-import"
        and type(manifest.get("version")) is int
        and manifest["version"] == 1,
        "expected native OpenBot import v1",
    )
    source = manifest.get("source")
    require(
        isinstance(source, dict) and source.get("url") == OPENBOT,
        "missing OpenBot attribution in source metadata",
    )
    bounded(source.get("app"), 64, "source app")
    agents = manifest.get("agents")
    require(isinstance(agents, list) and len(agents) == len(AGENT_KEYS), "expected seven manifest agents")
    keys, callsigns, titles, skill_paths, charters = set(), set(), set(), set(), set()
    ordered_keys = []
    for agent in agents:
        require(isinstance(agent, dict), "expected a manifest agent object")
        key = agent.get("key")
        require(isinstance(key, str) and SLUG.fullmatch(key), "invalid agent key")
        distinct(key, keys, "agent key")
        ordered_keys.append(key)
        name = bounded(agent.get("name"), 80, f"{key} name")
        callsign, _, role = name.partition(" — ")
        require(
            CALLSIGN.fullmatch(callsign) and role.strip() and callsign.casefold() not in {"agent", "role", "team"},
            f"{key} needs a proper callsign and role",
        )
        distinct(callsign.casefold(), callsigns, "agent callsign")
        distinct(bounded(agent.get("title"), 120, f"{key} title").casefold(), titles, "agent title")
        description = bounded(agent.get("description"), 2000, f"{key} description")
        require(
            description.endswith(DESCRIPTION_END) and description[: -len(DESCRIPTION_END)].strip(),
            f"invalid {key} operating description or missing charter reminder",
        )
        require(agent.get("avatar") is None, f"{key} must use the default avatar in this text-only team")
        folder = f"agents/{key}/files"
        charter = f"{folder}/AGENTS.md"
        require(agent.get("files") == folder and text.get(charter, "").strip(), f"missing {key} workspace charter")
        charters.add(charter)
        owned_skills = agent.get("skills")
        require(isinstance(owned_skills, list) and len(owned_skills) == 1, f"expected one owned skill for {key}")
        path = owned_skills[0]
        prefix = f"agents/{key}/skills/"
        require(path == f"{prefix}hotpath-rust-port-{key}", f"invalid {key} skill path")
        slug = path[len(prefix):]
        skill_paths.add(f"{path}/SKILL.md")
        check_skill(path, slug, files, text)
        check_memories(agent, 64, key)
        require(agent.get("routines", []) == [], f"{key} must start hotpath porting from explicit inputs")

    require(
        {name for name in files if name.startswith("agents/") and name.endswith("/files/AGENTS.md")} == charters,
        "workspace charters and manifest agents differ",
    )
    require(tuple(ordered_keys) == AGENT_KEYS, "unexpected hotpath rust port agent keys or roster order")
    shipped_skills = {name for name in files if name.startswith("agents/") and name.endswith("/SKILL.md")}
    require(shipped_skills == skill_paths, "shipped skills and manifest skills differ")
    channels = manifest.get("channels")
    require(isinstance(channels, list) and len(channels) == 1 and isinstance(channels[0], dict), "expected one team channel")
    channel = channels[0]
    require(channel.get("key") == "hotpath-rust-port", "expected the hotpath-rust-port channel")
    for field, cap in (("name", 80), ("title", 120), ("instructions", 2000)):
        bounded(channel.get(field), cap, f"channel {field}")
    members = channel.get("members")
    require(members == list(AGENT_KEYS), "channel members must match the seven agents in roster order")
    require(channel.get("lead") == "lead", "Soren must lead the hotpath-rust-port channel")
    check_memories(channel, 32, "channel")
    require(channel.get("routines", []) == [], "the channel must start hotpath porting from explicit inputs")


def markdown_tokens(tokens):
    for token in tokens:
        yield token
        yield from markdown_tokens(token.children or [])


def anchors(tokens):
    result = set()
    for index, token in enumerate(tokens[:-1]):
        if token.type != "heading_open":
            continue
        label = "".join(
            child.content for child in tokens[index + 1].children or [] if child.type in {"text", "code_inline"}
        )
        slug = "".join(
            char
            for char in label.lower().replace(" ", "-")
            if char in "-_" or unicodedata.category(char)[0] in "LMN"
        )
        unique = slug
        suffix = 1
        while unique in result:
            unique = f"{slug}-{suffix}"
            suffix += 1
        result.add(unique)
    return result


def check_links(files, text):
    markdown = {name: MARKDOWN.parse(body) for name, body in text.items() if name.endswith(".md")}
    headings = {name: anchors(tokens) for name, tokens in markdown.items()}
    directories = {str(parent) for name in files for parent in PurePosixPath(name).parents}
    for name, tokens in markdown.items():
        for token in markdown_tokens(tokens):
            link = token.attrGet("href" if token.type == "link_open" else "src")
            if not link:
                continue
            url = urlsplit(link)
            source_link = f"{REPOSITORY}/tree/main/"
            if link.startswith(source_link):
                target = unquote(urlsplit(link[len(source_link):]).path)
                require(target in directories, f"broken GitHub folder link in {name}")
                continue
            if url.scheme or url.netloc:
                require(url.scheme == "https" and url.hostname, f"expected an HTTPS link in {name}")
                continue
            path = unquote(url.path)
            if path.startswith("/"):
                target = posixpath.normpath(path.lstrip("/"))
            else:
                target = posixpath.normpath(posixpath.join(posixpath.dirname(name), path)) if path else name
            require(target in files or target in directories, f"broken relative link in {name}")
            if url.fragment and target in headings:
                fragment = unquote(url.fragment)
                require(
                    fragment in headings[target] or re.fullmatch(r"L\d+(?:-L\d+)?", fragment),
                    f"missing heading for a relative link in {name}",
                )


def validate(files):
    missing = (REQUIRED_FILES | QA_FILES | PILOT_FILES) - files.keys()
    require(not missing, f"missing release files: {', '.join(sorted(missing))}")
    tasks = [name for name in files if re.fullmatch(r"tasks/TASK-\d\d-[^/]+\.md", name)]
    require(
        sorted(name.split("-", 2)[1] for name in tasks) == [f"{i:02}" for i in range(1, 8)],
        "expected one task template for each of TASK-01 through TASK-07",
    )
    require(len(files) <= 200_000, "source exceeds the OpenBot archive file count limit")
    require(len(files[MANIFEST]) <= 64 * 1024 * 1024, "manifest exceeds the OpenBot read limit")
    text = scan_text(files)
    for document in ("README.md", "BOOTSTRAP.md"):
        opening = MARKDOWN.parse("\n".join(text[document].splitlines()[:8]))
        require(
            any(token.type == "link_open" and token.attrGet("href") == OPENBOT for token in markdown_tokens(opening)),
            f"missing prominent OpenBot link in {document}",
        )
    for name, body in text.items():
        require(body.strip(), f"empty source file: {name}")
        if name.endswith(".json"):
            decoded = json.loads(body, object_pairs_hook=unique_object, parse_constant=reject_constant)
            if name == MANIFEST:
                check_manifest(decoded, files, text)
        if name.endswith((".yml", ".yaml")):
            require(isinstance(yaml.load(body, Loader=UniqueYamlLoader), dict), f"invalid YAML mapping: {name}")
    check_links(files, text)


def check_zip(path, files):
    with ZipFile(path) as archive:
        seen = set()
        for entry in archive.infolist():
            name = entry.filename
            mode = entry.external_attr >> 16
            require(
                name == entry.orig_filename
                and not entry.is_dir()
                and entry.create_system == 3
                and stat.S_ISREG(mode),
                "ZIP must contain regular files only",
            )
            distinct(name.casefold(), seen, "ZIP path")
            require(name in files and entry.file_size == len(files[name]), f"unexpected ZIP path or size: {name}")
            require(archive.read(entry) == files[name], f"ZIP content differs from source: {name}")
        require(MANIFEST in seen, "ZIP must contain openbot-import.json at archive root")
        require(seen == {name.casefold() for name in files}, "ZIP is missing required source files")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--zip", type=Path, help="also verify the ZIP against the validated source files")
    args = parser.parse_args()
    try:
        files = source_data()
        validate(files)
        if args.zip:
            check_zip(args.zip, files)
    except (OSError, ValueError, BadZipFile, RuntimeError) as error:
        raise SystemExit(f"Validation failed: {error}") from None
    except yaml.YAMLError as error:
        mark = getattr(error, "problem_mark", None)
        where = f" at line {mark.line + 1}" if mark else ""
        raise SystemExit(f"Validation failed: invalid YAML{where}") from None
    target = "Source and matching ZIP" if args.zip else "Source"
    print(f"{target} passed. OpenBot import v1, seven agents, seven skills, seven tasks, one channel, {len(files)} files.")


if __name__ == "__main__":
    main()
