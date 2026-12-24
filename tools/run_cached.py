#!/usr/bin/env python3
"""Replay a command's last result when nothing it can read has changed.

Usage: run_cached.py [--force] [--output FILE] NAME COMMAND...

The key covers the whole source tree rather than per-test dependencies, because
many tests read sources by path and a missed dependency would be a false pass.
Failures are replayed too. --output names a file that must still match.
"""
import argparse
import hashlib
import json
import os
import platform
import shutil
import subprocess
import sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
TOOLS = ('bash', 'cc', 'c++', 'python3', 'node', 'cmake', 'ninja', 'idf.py', 'riscv32-esp-elf-gcc')
ENV_NAMES = {'CC', 'CXX', 'CPATH', 'LIBRARY_PATH', 'SDKROOT', 'DEVELOPER_DIR', 'PYTHONPATH',
             'MACOSX_DEPLOYMENT_TARGET'}
ENV_PREFIXES = ('CFLAGS', 'CXXFLAGS', 'CPPFLAGS', 'LDFLAGS', 'C_INCLUDE', 'CPLUS_INCLUDE', 'CMAKE_',
                'IDF_', 'ESP_', 'MUSE_', 'PASSPORT_', 'SDKCONFIG', 'ASAN_', 'UBSAN_')


def output(*command: str) -> str:
    result = subprocess.run(command, cwd=ROOT, stdout=subprocess.PIPE, stderr=subprocess.STDOUT)
    return f'{result.returncode} {result.stdout.decode(errors="replace")}'


def stamp(path: str) -> str:
    info = os.stat(path)
    return f'{path} {info.st_size} {info.st_mtime_ns}'


def file_digest(path: Path) -> str:
    if path.is_symlink():
        return 'link ' + os.readlink(path)
    if not path.is_file():
        return 'absent'
    return f'{path.stat().st_mode & 0o111} {hashlib.sha256(path.read_bytes()).hexdigest()}'


def tool_id(name: str) -> str:
    found = shutil.which(name)
    return f'{name} {stamp(os.path.realpath(found)) if found else None}'


def fingerprint(command: list[str]) -> str:
    with ThreadPoolExecutor() as pool:
        # /usr/bin/cc is a fixed shim on macOS, so ask the compiler itself.
        versions = [pool.submit(output, os.environ.get(variable) or default, '--version')
                    for variable, default in (('CC', 'cc'), ('CXX', 'c++'))
                    if shutil.which(os.environ.get(variable) or default)]
        if idf := os.environ.get('IDF_PATH'):
            versions.append(pool.submit(output, 'git', '-C', idf, 'rev-parse', 'HEAD'))
            versions.append(pool.submit(output, 'git', '-C', idf, 'diff', 'HEAD'))
        names = subprocess.run(['git', 'ls-files', '-zco', '--exclude-standard'], cwd=ROOT,
                               check=True, capture_output=True).stdout.decode().split('\0')
        parts = [platform.platform(), sys.version, *command, output('git', 'rev-parse', 'HEAD')]
        parts += [f'{name} {file_digest(ROOT / name)}' for name in sorted(set(names)) if name]
        # Ignored by git but compiled in; too large to read, so size and mtime.
        parts += sorted(stamp(os.path.join(folder, name))
                        for folder, _, files in os.walk(ROOT / 'managed_components') for name in files)
        parts += map(tool_id, TOOLS)
        parts += sorted(f'{key}={value}' for key, value in os.environ.items()
                        if (key in ENV_NAMES or key.startswith(ENV_PREFIXES))
                        and key != 'IDF_DEACTIVATE_FILE_PATH')
        parts += [version.result() for version in versions]
    return hashlib.sha256('\0'.join(parts).encode()).hexdigest()


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument('--force', action='store_true')
    parser.add_argument('--output', type=Path)
    parser.add_argument('name')
    parser.add_argument('command', nargs=argparse.REMAINDER)
    args = parser.parse_args()
    record = ROOT / '.cache/ci' / f'{args.name}.json'
    try:
        key = fingerprint(args.command)
    except subprocess.CalledProcessError:
        key = None  # Not a usable git checkout: always run.

    if key and not args.force:
        try:
            saved = json.loads(record.read_text(encoding='utf-8'))
        except (OSError, ValueError):
            saved = {}
        if saved.get('key') == key and (not args.output or saved['output'] == file_digest(args.output)):
            print(saved['log'], end='')
            print(f'{args.name}: inputs unchanged, replayed exit {saved["code"]} (--force to rerun)')
            return saved['code']

    process = subprocess.Popen(args.command, cwd=ROOT,
                               stdout=subprocess.PIPE, stderr=subprocess.STDOUT)
    log = ''
    for line in process.stdout:
        text = line.decode(errors='replace')
        log += text
        print(text, end='', flush=True)
    code = process.wait()
    # An edit made during the run means the result belongs to neither version.
    if key and code >= 0 and fingerprint(args.command) == key:
        record.parent.mkdir(parents=True, exist_ok=True)
        temporary = record.with_suffix('.tmp')
        temporary.write_text(json.dumps({'key': key, 'code': code, 'log': log,
                                         'output': args.output and file_digest(args.output)}), encoding='utf-8')
        temporary.replace(record)
    return code if code >= 0 else 128 - code


if __name__ == '__main__':
    sys.exit(main())
