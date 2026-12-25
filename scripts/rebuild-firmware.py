#!/usr/bin/env python3
"""Rebuild the Toolbox release from source, without reading release binaries."""
import argparse
from concurrent.futures import ThreadPoolExecutor
from hashlib import sha256
import json
from pathlib import Path
import re
import shutil
import subprocess
import sys
from tempfile import TemporaryDirectory

RESEARCH = Path(__file__).resolve().parents[1] / "firmware-research"
LOADER = RESEARCH / "module-loader"
APRS = RESEARCH / "on-radio-aprs"
STOCK = RESEARCH / "setup" / "stock"
PACKAGE = STOCK / "TD-H9-V1.0.38.fw"
INPUTS = ["--stock-image", STOCK / "app.bin", "--stock-package", PACKAGE]
FEATURES = ["--aprs-mute", "--disable-morse", "--dev-kiss", "--resident-beacon",
            "--flash-shared", "--resident-tx", "--far-menu", "--unified-menu"]
FAR_SIZE = 0x12000
sys.path.insert(0, str(RESEARCH / "h9-flasher"))
from h9_flasher import parse_firmware  # noqa: E402


def run(script, *args):
    print(f"Building with {script.relative_to(RESEARCH)}", flush=True)
    # combine_rc4 imports its sibling build.py. The other tools use isolated Python.
    flags = [] if script.name == "combine_rc4.py" else ["-I"]
    result = subprocess.run([sys.executable, *flags, script, *args], cwd=script.parent,
                            stdout=subprocess.PIPE, stderr=subprocess.STDOUT)
    if result.returncode:
        sys.stderr.buffer.write(result.stdout)
        result.check_returncode()


def pair(out, version, quick, band, modem, main_path, far_path):
    name = version if modem else version + "-no-modem"
    main = out / f"h9-toolbox-firmware-v{name}.fw"
    shutil.copyfile(main_path, main)
    far = far_path.read_bytes()
    # prepare_trial emits an unpadded menu + resident service. The combiner
    # already emits a complete far image for presets with the modem updater.
    if not modem and 0 < len(far) < FAR_SIZE:
        far = far.ljust(FAR_SIZE, b"\xff")
    if len(far) != FAR_SIZE:
        raise ValueError(f"{name}: invalid far payload size {len(far)}")
    (out / f"h9-toolbox-v{name}-far.bin").write_bytes(far)
    firmware = parse_firmware(main)
    print(f"Built {name}  {firmware.package_sha256}", flush=True)
    return dict(id=name, quickControls=quick, band33cm=band, includeModem=modem,
                packageSha256=firmware.package_sha256, imageSha256=firmware.image_sha256,
                farSha256=sha256(far).hexdigest())


def build_variant(release, out, quick, band):
    version = release + ("" if quick else "-no-quick") + ("" if band else "-no-33cm")
    options = []
    if not quick:
        options.append("--no-quick-change")
    if not band:
        options.append("--no-33cm")
    print(f"Starting {version} with and without the modem updater", flush=True)
    # The upstream Docker wrappers require these paths beneath their source trees.
    with (TemporaryDirectory(dir=LOADER / "build") as work,
          TemporaryDirectory(dir=APRS / "build") as combined):
        base, modem = Path(work), Path(combined)
        run(LOADER / "build.py", *INPUTS, "--output", base, "--firmware-version",
            release, *FEATURES, *options)
        run(LOADER / "menu-replacement" / "prepare_trial.py", base, "--stock-base", PACKAGE)
        run(APRS / "combine_rc4.py", base, "--stock-package", PACKAGE, "--output",
            modem, "--version", release)
        if quick and band:
            run(LOADER / "publish_catalog.py", "--smartbeacon", "--bundle",
                base / "h9_modules.bin", "--output", out / "apps")
        return [
            pair(out, version, quick, band, True,
                 modem / f"h9-toolbox-firmware-v{release}.fw", modem / f"h9-toolbox-v{release}-far.bin"),
            pair(out, version, quick, band, False,
                 base / "h9_toolbox_modules_OFFLINE_EXPERIMENT.fw", base / "unified-far-0xEA000.bin"),
        ]


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output", type=Path, help="New directory for just the rebuilt deliverables")
    parser.add_argument("--jobs", type=int, choices=range(1, 5), default=2)
    args = parser.parse_args()
    release = (LOADER / "VERSION").read_text().strip()
    if not re.fullmatch(r"[0-9]+\.[0-9]+\.[0-9]+(?:-rc\.[0-9]+)?", release):
        raise ValueError(f"Invalid release {release!r}")
    out = args.output.resolve()
    out.mkdir(parents=True, exist_ok=False)
    for folder in (LOADER, APRS):
        (folder / "build").mkdir(exist_ok=True)
    run(RESEARCH / "resource-service" / "build.py", "--stage", "bb-s2", *INPUTS)
    # Preserve the upstream manifest's order regardless of job completion order.
    with ThreadPoolExecutor(max_workers=args.jobs) as pool:
        jobs = [pool.submit(build_variant, release, out, quick, band)
                for quick in (True, False) for band in (True, False)]
        builds = [row for job in jobs for row in job.result()]
    (out / "builds.json").write_text(json.dumps(builds, indent=2) + "\n")


if __name__ == "__main__":
    main()
