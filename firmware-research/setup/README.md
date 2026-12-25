# Setting up a machine for the firmware research

Everything the builds and radio tools need that is not stored in the repo,
fetched and checked by hash. Run from the repository root.

| Step | Command | Result |
|---|---|---|
| 1. Python tools | `python3 -m venv ~/h9usb && ~/h9usb/bin/pip install -r firmware-research/setup/requirements.txt` | hidapi + pyusb for `h9-flasher/`, `hid-recovery/` and the probes. macOS: also `brew install libusb`. |
| 2. Stock firmware | `python3 -I firmware-research/setup/fetch_stock.py` | `setup/stock/TD-H9-V1.0.38.fw` (`c4d0beb5…`) and `app.bin` (`11a07bc0…`), from the pinned Type-C v1.0.38 ZIP on the TDH9 GitHub mirror (7.1 MB). Offline: `--zip <file>` or `--fw <file>`. |
| 3. JieLi toolchain | `sh firmware-research/toolchain/jieli/setup.sh` | Extracts the bundled archive (`a1545cdd…`, 135 MB extracted). |
| 4. Docker images | `docker build --platform linux/amd64 -t h9-jieli firmware-research/toolchain`<br>`docker build --platform linux/amd64 -t h9-jieli-dev -f firmware-research/toolchain/Dockerfile.dev firmware-research/toolchain` | `h9-jieli` runs the JieLi tools (x86-64); `h9-jieli-dev` adds gcc for the Doom host tests. On Apple Silicon: `colima start --vm-type vz --vz-rosetta`. |
| 5. DMC100-Doom (Doom only) | `sh firmware-research/setup/fetch_dmc100.sh` | `setup/dmc100` at commit `0cdc78eb…` with the TD-H9 pack patch applied (git clone from GitHub). |

The stock firmware is TIDRADIO's and DMC100-Doom is a separate GPL-2.0
project; both stay out of git (`setup/.gitignore`).

After setup, the Doom firmware builds with no path arguments:

```sh
python3 -I firmware-research/doom-firmware/build.py      # uses setup/stock, setup/dmc100, the bundled toolchain
python3 -I firmware-research/doom-firmware/test/host_test.py --pack <DOOM.DAT>
```

The Doom game pack and music for the radio are already in the repo
(`dist/doom/files/`). Regenerating them needs Freedoom 0.13.0
(`freedoom-0.13.0.zip`, BSD, SHA-256 `3f9b264f…`), DMC100's `tools/conv`
and `doom-firmware/music.py`.

The flasher needs root for USB mass storage: run it as
`sudo ~/h9usb/bin/python firmware-research/h9-flasher/h9_flasher.py …`. The
HID tools (PTT+2) do not need root.

## Reproduce the H9 Toolbox release

Open **Actions → Rebuild and verify H9 Toolbox firmware**. The workflow runs on
relevant changes to `main` and `ci/rebuild-rc15` and on pull requests to `main`.
Once it is on the default branch, **Run workflow** starts a fresh check on
demand. No radio, USB access or repository secrets are required.

The workflow builds all eight combinations of Quick Change, 33 cm and the
modem updater using the stock 1.0.38 input, the bundled compiler and Docker.
It reads the release from `module-loader/VERSION`. It excludes release files
from the build checkout and fetches the [upstream snapshot](https://github.com/melidosian/h9toolbox/tree/1cf62a97f71721b021b58bbb27c0ba0ccf9fd3dc)
separately after compilation. A version change requires reviewing and updating
`UPSTREAM_SHA` in the workflow to a matching upstream release.

The run summary lists SHA-256 values and reports any missing or extra files,
size changes and first differing byte offsets. A successful run provides a
verified artifact for 14 days with the eight `.fw` and `-far.bin` pairs,
`builds.json`, the App Manager files and a fresh `SHA256SUMS`. The upstream
checksums cover its README too. The README itself is excluded from the build
comparison. This workflow does not publish a release or write to a radio.

For a local check on Linux with Python 3.10 or newer, complete steps 2, 3
and the `h9-jieli` part of step 4 above. From the repository root, use a fresh
output directory and a separate checkout of the same upstream commit.

```sh
release=$(cat firmware-research/module-loader/VERSION)
work=$(mktemp -d)
python3 -I scripts/rebuild-firmware.py "$work/rebuilt"
python3 -I scripts/verify-firmware-rebuild.py \
  "/path/to/upstream/firmware-research/module-loader/releases/$release" \
  "$work/rebuilt" "$work/report.md"
(cd "$work/rebuilt" && sha256sum --check SHA256SUMS)
```
