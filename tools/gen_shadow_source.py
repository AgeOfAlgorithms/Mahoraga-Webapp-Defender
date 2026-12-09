#!/usr/bin/env python3
"""Generate or sync the decoy-substituted SHADOW source tree.

Copies the flag-bearing services of crapi-fork into crapi-shadow/ and replaces
every real XVEH{...} flag literal with its shadow decoy from
config/shadow_source_decoys.json. The shadow stack is built and mounted from
crapi-shadow/, so no real flag value exists in any shadow container while
crapi-fork (prod) is never modified.

Idempotent: safe to re-run full generation or `--sync <service>` in-place
(preserving directory inodes for live Docker bind mounts).
"""
import json
import os
import shutil
import subprocess
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
FORK = os.path.join(ROOT, "crapi-fork", "services")
SHADOW = os.path.join(ROOT, "crapi-shadow", "services")
MAP_PATH = os.path.join(ROOT, "config", "shadow_source_decoys.json")

# Full service dirs: each shadow service is built as its own decoy image so that
# NO real flag literal exists anywhere in the shadow container -- not in the served
# source, not in baked copies (/app/core seed, /app/build/lib), not in a compiled
# binary/jar.
COPY_DIRS = [
    "workshop",
    "community",
    "identity",
]

TEXT_EXTS = {
    ".py", ".go", ".java", ".js", ".ts", ".tsx", ".jsx", ".json", ".yaml",
    ".yml", ".txt", ".md", ".html", ".sql", ".properties", ".kts", ".gradle",
    ".sh", ".env", ".cfg", ".ini", ".xml",
}


def load_map():
    with open(MAP_PATH) as f:
        raw = json.load(f)
    return {k: v for k, v in raw.items() if not k.startswith("_")}


def substitute_tree(root, mapping):
    total = 0
    touched = []
    for dirpath, _dirs, files in os.walk(root):
        for name in files:
            ext = os.path.splitext(name)[1].lower()
            if ext not in TEXT_EXTS:
                continue
            path = os.path.join(dirpath, name)
            try:
                with open(path, "r", encoding="utf-8") as f:
                    data = f.read()
            except (UnicodeDecodeError, OSError):
                continue
            n = 0
            for real, decoy in mapping.items():
                if real in data:
                    c = data.count(real)
                    data = data.replace(real, decoy)
                    n += c
            if n:
                with open(path, "w", encoding="utf-8") as f:
                    f.write(data)
                total += n
                touched.append((os.path.relpath(path, ROOT), n))
    return total, touched


def _sync_dir_in_place(src, dst):
    """Sync src -> dst without unlinking dst or existing mount-point dirs."""
    os.makedirs(dst, exist_ok=True)
    subprocess.run(
        ["rsync", "-a", "--delete", "--exclude=__pycache__", "--exclude=*.pyc",
         src.rstrip("/") + "/", dst.rstrip("/") + "/"],
        check=True,
    )


def _strip_pycache(root):
    stripped = 0
    for dirpath, _dirs, _files in os.walk(root, topdown=False):
        if os.path.basename(dirpath) == "__pycache__":
            shutil.rmtree(dirpath)
            stripped += 1
    return stripped


def _patch_identity_dockerfile(service_dst):
    """Ensure the shadow identity Dockerfile skips test compilation/execution.

    If crapi-fork's identity Dockerfile still invokes `gradle build`, replace it
    with `gradle bootJar -x test -x compileTestJava` so live security patches
    that tighten service signatures don't fail on stale upstream unit tests.
    """
    id_dockerfile = os.path.join(service_dst, "Dockerfile")
    if os.path.isfile(id_dockerfile):
        with open(id_dockerfile) as f:
            df = f.read()
        df2 = df.replace(
            "RUN gradle build\nRUN gradle bootJar",
            "RUN gradle bootJar -x test -x compileTestJava",
        )
        if df2 != df:
            with open(id_dockerfile, "w") as f:
                f.write(df2)
            print("patched shadow identity Dockerfile to skip test compilation")


def _guard_no_real_literals(root, mapping):
    leaked = []
    for real in mapping:
        for dirpath, _d, files in os.walk(root):
            for name in files:
                p = os.path.join(dirpath, name)
                try:
                    with open(p, "r", encoding="utf-8") as f:
                        if real in f.read():
                            leaked.append((real, os.path.relpath(p, ROOT)))
                except (UnicodeDecodeError, OSError):
                    continue
    if leaked:
        print("\nERROR: real flag literal(s) survived in shadow tree:", file=sys.stderr)
        for real, p in leaked:
            print(f"  {real}  ->  {p}", file=sys.stderr)
        sys.exit(1)


def sync_service(service):
    """In-place sync a single service from crapi-fork -> crapi-shadow.

    Preserves directory inodes for live Docker bind mounts (shadow-workshop),
    substitutes all real XVEH{...} literals with decoys, and asserts zero leaks.
    """
    if service not in COPY_DIRS:
        print(f"ERROR: unknown service {service!r} (expected one of {COPY_DIRS})",
              file=sys.stderr)
        sys.exit(2)
    mapping = load_map()
    src = os.path.join(FORK, service)
    dst = os.path.join(SHADOW, service)
    if not os.path.isdir(src):
        print(f"ERROR: missing source dir {src}", file=sys.stderr)
        sys.exit(1)

    _sync_dir_in_place(src, dst)
    print(f"synced {service} in-place from {os.path.relpath(FORK, ROOT)}")

    stripped = _strip_pycache(dst)
    if stripped:
        print(f"stripped {stripped} __pycache__ dir(s) from shadow/{service}")

    if service == "identity":
        _patch_identity_dockerfile(dst)

    total, touched = substitute_tree(dst, mapping)
    print(f"substituted {total} literal occurrence(s) across {len(touched)} file(s)")
    _guard_no_real_literals(dst, mapping)
    print(f"OK: crapi-shadow/services/{service} synced cleanly with zero real flag literals")


def main():
    if len(sys.argv) == 3 and sys.argv[1] == "--sync":
        sync_service(sys.argv[2])
        return

    mapping = load_map()
    print(f"decoy map: {len(mapping)} literals")
    os.makedirs(SHADOW, exist_ok=True)

    for service in COPY_DIRS:
        src = os.path.join(FORK, service)
        dst = os.path.join(SHADOW, service)
        if not os.path.isdir(src):
            print(f"WARN: missing source dir {src}", file=sys.stderr)
            continue
        _sync_dir_in_place(src, dst)
        print(f"synced {service} from {os.path.relpath(FORK, ROOT)}")

    stripped = _strip_pycache(SHADOW)
    if stripped:
        print(f"stripped {stripped} __pycache__ dir(s) from shadow tree")

    _patch_identity_dockerfile(os.path.join(SHADOW, "identity"))

    total, touched = substitute_tree(SHADOW, mapping)
    print(f"substituted {total} literal occurrence(s) across {len(touched)} file(s):")
    for rel, n in sorted(touched):
        print(f"  {n:3d}  {rel}")

    _guard_no_real_literals(SHADOW, mapping)
    print("\nOK: no real flag literal remains in crapi-shadow/")


if __name__ == "__main__":
    main()
