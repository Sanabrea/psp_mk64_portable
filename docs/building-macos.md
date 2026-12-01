# Building on macOS (Apple Silicon)

These are the steps used to build the EBOOT on an Apple Silicon Mac (macOS 27, December 2026), from a clean machine with only Homebrew and Python 3. The result is the normal EBOOT, which asks for the ROM next to it. It contains no game data.

## 1. Tools

```sh
brew install make ninja cmake libmpc gmp mpfr isl libusb-compat libarchive gpgme
```

- `make` installs GNU make 4 as `gmake`.
- `psp-gcc` from the prebuilt toolchain links against `libmpc`, `gmp`, `mpfr` and `isl` from Homebrew. Without them every compile stops with `internal compiler error: Abort trap: 6`.

The PSP toolchain is the prebuilt macOS arm64 release of [pspdev](https://github.com/pspdev/pspdev/releases) (tested with `v20261101`, `psp-gcc 15.2.0`):

```sh
cd ~
curl -LO https://github.com/pspdev/pspdev/releases/download/v20261101/pspdev-macos-latest-arm64.tar.gz
tar -xzf pspdev-macos-latest-arm64.tar.gz           # -> ~/pspdev
xattr -dr com.apple.quarantine ~/pspdev
```

Python with Pillow, in a virtual environment inside the repository:

```sh
python3 -m venv .venv
.venv/bin/pip install Pillow
```

## 2. The ROM

You need your own Mario Kart 64 (USA) ROM. The build wants it big-endian, as `baserom.us.z64` in the repository root. `rom_to_z64.py` converts a `.n64` or `.v64` dump and checks the SHA-1:

```sh
.venv/bin/python tools/psp/rom_to_z64.py "/path/to/Mario Kart 64 (USA).n64" baserom.us.z64
```

`baserom*.z64` is in `.gitignore`. Never commit it.

## 3. Build

```sh
git submodule update --init --recursive
export PATH="/opt/homebrew/opt/make/libexec/gnubin:$PWD/.venv/bin:$HOME/pspdev/bin:$PATH"
export PSPDEV=$HOME/pspdev

# host tools and asset extraction (once)
gmake -C tools mio0 n64graphics displaylist_packer n64cksum tkmk00 extract_data_for_mio
python3 extract_assets.py us
cmake -S tools/torch -B tools/torch/cmake-build-release -G Ninja \
      -DCMAKE_PROJECT_INCLUDE="$PWD/tools/psp/torch_fmt_fix.cmake"
cmake --build tools/torch/cmake-build-release
tools/torch/cmake-build-release/torch code   baserom.us.z64
tools/torch/cmake-build-release/torch header baserom.us.z64

# the PSP build
gmake -f Makefile.psp -j8            # -> build/psp/EBOOT.PBP
```

Copy `build/psp/EBOOT.PBP` and your ROM into `ms0:/PSP/GAME/MK64Portable/`. All PSPs that play together over ad hoc need the same build.

## Personal build with the ROM inside the EBOOT

`gmake -f Makefile.psp eboot-rom` writes `build/psp/with-rom/EBOOT.PBP`. It packs `baserom.us.z64` (or `EMBED_ROM=<file>`) into the EBOOT's DATA.PSAR as the `ROM1` entry, so nothing has to be copied next to it.

- On the first start the game uses a ROM file next to the EBOOT if there is one. Otherwise it reads the packed one in place, without loading the 12 MB into memory.
- It has the same code and build id as the normal EBOOT, so the two play ad hoc together.

**This EBOOT contains Nintendo's game. It is for your own PSP only: never publish, upload or share it.**
