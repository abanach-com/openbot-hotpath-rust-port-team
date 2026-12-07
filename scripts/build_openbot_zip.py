#!/usr/bin/env python3
"""Build a deterministic Hotpath Rust Port OpenBot import and source ZIP."""

import json
import shutil
import stat
from pathlib import Path
from tempfile import NamedTemporaryFile
from zipfile import ZipFile, ZipInfo


ROOT = Path(__file__).resolve().parents[1]
ASSET = "openbot-hotpath-rust-port-team.zip"
SOURCE_ROOTS = (
    "openbot-import.json", "README.md", "BOOTSTRAP.md", "LICENSE", ".gitignore",
    "agents", "docs", "tasks", "scripts", ".github", "examples",
)
PILOT_DIR = ROOT / "examples" / "pilot"
PILOT_FILES = {
    "README.md",
    "host_app.py",
    "run.py",
    "rust_kernels/Cargo.toml",
    "rust_kernels/Cargo.lock",
    "rust_kernels/src/lib.rs",
}
REQUIRED_FILES = {
    "openbot-import.json", "README.md", "BOOTSTRAP.md", "LICENSE", ".gitignore",
    "docs/ARCHITECTURE.md", "docs/WORKFLOWS.md", "scripts/build_openbot_zip.py",
} | {f"examples/pilot/{name}" for name in PILOT_FILES}
EXCLUDED_NAMES = {
    ".git", ".hg", ".svn", ".openbot", ".idea", ".vscode", ".ds_store", "thumbs.db",
    "node_modules", ".venv", "venv", "__pycache__", ".pytest_cache", ".mypy_cache",
    ".ruff_cache", ".cache", "target", "dist", "build", "out", "coverage",
    "evidence", "artifacts", "pilot-report.json", "generated", "tmp",
    ".aws", ".ssh", ".gnupg", ".netrc", "_netrc", ".npmrc", ".pypirc",
    "credentials", "credentials.json", "secrets", "secrets.json",
    "id_rsa", "id_dsa", "id_ecdsa", "id_ed25519",
}
EXCLUDED_SUFFIXES = (
    ".pyc", ".pyo", ".pyd", ".so", ".dylib", ".dll", ".log", ".pem", ".key",
    ".p12", ".pfx", ".zip", ".zipx", ".tar", ".tgz", ".gz", ".bz2", ".tbz",
    ".tbz2", ".xz", ".txz", ".zst", ".tzst", ".7z", ".rar", ".jar", ".war",
    ".whl", ".egg",
)


def excluded(name):
    name = name.casefold()
    return (
        name in EXCLUDED_NAMES
        or name.startswith(".env")
        or ("private" in name and "key" in name.split("private", 1)[1])
        or name.endswith(EXCLUDED_SUFFIXES)
    )


def checked_mode(path):
    info = path.lstat()
    attributes = getattr(info, "st_file_attributes", 0)
    if stat.S_ISLNK(info.st_mode) or attributes & stat.FILE_ATTRIBUTE_REPARSE_POINT:
        raise ValueError(f"links and reparse points cannot be included: {path}")
    if any(char in path.name for char in '\\:<>"|?*') or path.name.endswith((" ", ".")):
        raise ValueError(f"file name cannot be unpacked safely across platforms: {path}")
    return info.st_mode


def pilot_child_allowed(child):
    rel = child.relative_to(PILOT_DIR).as_posix()
    return rel in PILOT_FILES or any(entry.startswith(f"{rel}/") for entry in PILOT_FILES)


def source_files(path):
    if excluded(path.name):
        return
    mode = checked_mode(path)
    if stat.S_ISDIR(mode):
        for child in path.iterdir():
            if path == ROOT / "examples" and child.name != "pilot":
                continue
            # Pilot allowlist prevents local Cargo target/ builds or pilot-report.json from entering the ZIP.
            if (path == PILOT_DIR or PILOT_DIR in path.parents) and not pilot_child_allowed(child):
                continue
            yield from source_files(child)
    elif stat.S_ISREG(mode):
        if PILOT_DIR in path.parents and path.relative_to(PILOT_DIR).as_posix() not in PILOT_FILES:
            return
        yield path
    else:
        raise ValueError(f"not a regular file or directory: {path}")


def collect_files():
    files = {}
    casefolded = set()
    for name in SOURCE_ROOTS:
        path = ROOT / name
        try:
            path.lstat()
        except FileNotFoundError:
            continue
        for file in source_files(path):
            member = file.relative_to(ROOT).as_posix()
            folded = member.casefold()
            if folded in casefolded:
                raise ValueError(f"archive paths differ only by case: {member}")
            casefolded.add(folded)
            files[member] = file
    return files


def check_inputs(files):
    missing = REQUIRED_FILES - files.keys()
    if missing:
        raise ValueError(f"missing release inputs: {', '.join(sorted(missing))}")
    if not any(name.startswith("tasks/TASK-") and name.endswith(".md") for name in files):
        raise ValueError("the archive needs a task template under tasks/")

    manifest = json.loads(files["openbot-import.json"].read_text(encoding="utf-8"))
    if (
        not isinstance(manifest, dict)
        or manifest.get("format") != "openbot-agent-import"
        or type(manifest.get("version")) is not int
        or manifest["version"] != 1
        or not isinstance(manifest.get("agents"), list)
        or not manifest["agents"]
    ):
        raise ValueError("expected an OpenBot agent import manifest v1 with agents")

    for agent in manifest["agents"]:
        if not isinstance(agent, dict):
            raise ValueError("each manifest agent must be an object")
        charter = f"{agent.get('files')}/AGENTS.md"
        if charter not in files or not files[charter].read_text(encoding="utf-8").strip():
            raise ValueError(f"missing manifest charter: {charter}")
        skills = agent.get("skills")
        if not isinstance(skills, list) or not skills:
            raise ValueError(f"missing manifest skills for {agent.get('key')}")
        for folder in skills:
            skill = f"{folder}/SKILL.md"
            if skill not in files or not files[skill].read_text(encoding="utf-8").strip():
                raise ValueError(f"missing manifest skill: {skill}")
        avatar = agent.get("avatar")
        if avatar is not None and (not isinstance(avatar, str) or avatar not in files):
            raise ValueError(f"missing manifest avatar for {agent.get('key')}")


def build_archive(files):
    destination = ROOT / "dist"
    destination.mkdir(exist_ok=True)
    if not stat.S_ISDIR(checked_mode(destination)):
        raise ValueError("dist must be a directory")
    output = destination / ASSET

    with NamedTemporaryFile(dir=destination, prefix=".openbot-build-", delete=False) as temp:
        staging = Path(temp.name)
    try:
        # Fixed metadata and stored bytes make builds independent of filesystem timestamps and zlib.
        with ZipFile(staging, mode="w") as archive:
            for name in sorted(files):
                path = files[name]
                info = ZipInfo(name, date_time=(1980, 1, 1, 0, 0, 0))
                info.create_system = 3
                info.external_attr = (stat.S_IFREG | 0o644) << 16
                info.file_size = path.stat().st_size
                with path.open("rb") as source, archive.open(info, mode="w") as member:
                    shutil.copyfileobj(source, member)
        staging.replace(output)
    finally:
        staging.unlink(missing_ok=True)
    return output


def main():
    try:
        files = collect_files()
        check_inputs(files)
        output = build_archive(files)
    except (OSError, ValueError, RecursionError) as error:
        raise SystemExit(f"Could not build the OpenBot ZIP: {error}") from None
    print(f"Built {output.relative_to(ROOT).as_posix()} with {len(files)} files.")


if __name__ == "__main__":
    main()
