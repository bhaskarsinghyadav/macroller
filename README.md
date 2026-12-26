# PadPilot

PadPilot (in the `macroller` repository) maps a supported game controller to
keyboard and pointer input on macOS. It uses a focused control panel, sensible
out-of-the-box settings, and optional Pro controls for fine-tuning stick
response.

## Download

[**Download the complete PadPilot source bundle (.zip)**](https://github.com/bhaskarsinghyadav/macroller/archive/refs/heads/main.zip)

After extracting the ZIP, launch `python3 app.py` from the extracted folder.
On first launch, PadPilot prepares its Rust backend automatically. This download
contains the complete app source, not a prebuilt signed macOS installer.

## Start

Requirements: macOS, Python 3 with Tkinter, and Apple's Xcode Command Line
Tools. No third-party Python or Rust libraries are required.

Launch the app:

```sh
python3 app.py
```

PadPilot prepares its Rust backend automatically. If Rust is missing, it downloads
the official installer and installs the minimal stable toolchain in your user
account. Internet access is only needed for that initial setup. If Apple's
command-line tools are missing, macOS requires you to run `xcode-select --install`.

Connect a controller over USB or put it in Bluetooth pairing mode. PadPilot
automatically searches for supported controllers and uses the first one macOS
reports. macOS may still require Bluetooth pairing approval in System Settings.

## Controls

The default mode keeps a balanced pointer-sensitivity range and uses smooth
stick response defaults. Turn on **Pro mode** to unlock a wider sensitivity
range and adjust:

- Stick deadzone
- Pointer movement scale (software setting, not hardware DPI)
- Response curve, from fine aim to faster turns
- Movement activation threshold

Turning Pro mode off restores the recommended safe settings. The controls apply
live while mapping is active.

Default controller mapping:

| Controller | Output |
| --- | --- |
| Left stick | W / A / S / D |
| Right stick | Pointer movement |
| A / B / X / Y | Space / E / R / Q |
| Left / right bumper | Shift / Control |
| Menu | Escape |
| D-pad | Arrow keys |

## Permissions and compatibility

Allow the app (or the Python executable launching it) under **System Settings →
Privacy & Security → Accessibility** so macOS permits synthetic keyboard and
pointer events. Restart mapping after granting permission.

This app emulates keyboard and mouse input; it does not create a virtual gamepad
or guarantee compatibility with every Steam, Xbox, Epic, or other game. Games
must support keyboard/mouse controls. Some games, especially those with
anti-cheat systems, may reject input emulation. For those games, use the
platform's supported controller configuration or a virtual gamepad solution.

## Tests

Rust unit tests simulate stick and D-pad inputs, so the mapping can be verified
without a physical controller. They do not test macOS Accessibility permission
or real controller discovery.

```sh
python3 -m unittest discover -s . -p 'test_*.py' -v
cargo fmt --manifest-path backend/Cargo.toml -- --check
cargo test --manifest-path backend/Cargo.toml
cargo build --manifest-path backend/Cargo.toml
clang -fobjc-arc -Wall -Wextra -c native/controller_bridge.m -o /tmp/controller_bridge.o
```
