#!/usr/bin/env python3
"""Compare an independently rebuilt release with a checked-out upstream release."""
import argparse
from hashlib import sha256
from pathlib import Path
import subprocess


def files(root):
    if not root.is_dir():
        raise SystemExit(f"Missing directory: {root}")
    paths = set()
    for path in root.rglob("*"):
        if path.is_symlink():
            raise SystemExit(f"Unexpected symlink: {path}")
        if path.is_file():
            paths.add(path.relative_to(root).as_posix())
    return paths


def compare(reference, rebuilt, report):
    subprocess.run(["sha256sum", "--check", "--strict", "--quiet", "SHA256SUMS"],
                   cwd=reference, check=True)
    # The upstream README and its checksum list are editorial inputs, not build products.
    expected = files(reference) - {"README.md", "SHA256SUMS"}
    actual = files(rebuilt)
    main_count = sum(name.endswith(".fw") for name in expected)
    far_count = sum(name.endswith("-far.bin") for name in expected)
    if (main_count, far_count) != (8, 8) or not {"builds.json", "apps/catalog.json"} <= expected:
        raise SystemExit("Expected eight upstream pairs with a release manifest and app catalogue")

    errors, matches = [], []
    for name in sorted(expected | actual):
        if name not in actual:
            errors.append(f"Missing output: {name}")
        elif name not in expected:
            errors.append(f"Unexpected output: {name}")
        else:
            original = (reference / name).read_bytes()
            result = (rebuilt / name).read_bytes()
            if result == original:
                matches.append(f"{sha256(result).hexdigest()}  {name}")
                continue
            offset = next((i for i, (a, b) in enumerate(zip(original, result)) if a != b),
                          min(len(original), len(result)))
            errors.append(f"{name} differs at 0x{offset:X} (zero-based)\n"
                          f"  upstream  {len(original)} bytes  {sha256(original).hexdigest()}\n"
                          f"  rebuilt   {len(result)} bytes  {sha256(result).hexdigest()}")

    status = "FAIL" if errors else "PASS"
    lines = [f"## {status} · H9 Toolbox {reference.name}", "",
             f"{len(matches)} of {len(expected)} upstream outputs matched byte for byte.",
             f"Expected {main_count} main packages, {far_count} far images, "
             "the release manifest and the complete app catalogue.", ""]
    if errors:
        lines += ["### Differences", "", "```", *errors, "```", ""]
    lines += ["### Matching SHA-256 values", "", "```", *matches, "```", ""]
    summary = "\n".join(lines)
    report.write_text(summary, encoding="utf-8")
    print(summary)
    if errors:
        raise SystemExit(f"{len(errors)} release differences")
    # Keep the downloadable checksums relative to the rebuilt artifact root.
    (rebuilt / "SHA256SUMS").write_text("\n".join(matches) + "\n")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("reference", type=Path)
    parser.add_argument("rebuilt", type=Path)
    parser.add_argument("report", type=Path)
    args = parser.parse_args()
    compare(args.reference, args.rebuilt, args.report)
