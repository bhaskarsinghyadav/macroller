import os
import platform
import shutil
import subprocess
import tempfile
import urllib.request
from pathlib import Path


ROOT = Path(__file__).resolve().parent
MANIFEST = ROOT / "backend" / "Cargo.toml"
BACKEND = ROOT / "backend" / "target" / "debug" / "controller-bridge"


class BootstrapError(RuntimeError):
    pass


def find_cargo(path=None, home=None):
    search_path = os.environ.get("PATH", "") if path is None else path
    cargo = shutil.which("cargo", path=search_path)
    if cargo:
        return Path(cargo)

    cargo_home = Path.home() if home is None else Path(home)
    candidates = (
        cargo_home / ".cargo" / "bin" / "cargo",
        Path("/opt/homebrew/bin/cargo"),
        Path("/usr/local/bin/cargo"),
    )
    return next((candidate for candidate in candidates if candidate.is_file()), None)


def rustup_download_url(machine=None):
    machine = platform.machine() if machine is None else machine
    targets = {
        "arm64": "aarch64-apple-darwin",
        "aarch64": "aarch64-apple-darwin",
        "x86_64": "x86_64-apple-darwin",
        "amd64": "x86_64-apple-darwin",
    }
    target = targets.get(machine.lower())
    if target is None:
        raise BootstrapError("Automatic Rust setup is not supported on {}.".format(machine))
    return "https://static.rust-lang.org/rustup/dist/{}/rustup-init".format(target)


def _install_rust(progress):
    url = rustup_download_url()
    progress("Downloading the official Rust installer…")
    try:
        with urllib.request.urlopen(url, timeout=30) as response:
            with tempfile.TemporaryDirectory(prefix="controller-mapper-") as temporary:
                installer = Path(temporary) / "rustup-init"
                with installer.open("wb") as destination:
                    shutil.copyfileobj(response, destination)
                installer.chmod(0o700)
                progress("Installing Rust in your user account (no administrator access)…")
                result = subprocess.run(
                    [
                        str(installer),
                        "--no-modify-path",
                        "-y",
                        "--profile",
                        "minimal",
                        "--default-toolchain",
                        "stable",
                    ],
                    check=False,
                    capture_output=True,
                    text=True,
                    timeout=600,
                )
    except (OSError, subprocess.SubprocessError) as exc:
        raise BootstrapError("Could not download or install Rust: {}".format(exc)) from exc
    if result.returncode:
        details = (result.stderr or result.stdout).strip()
        raise BootstrapError(
            "Rust installation failed (exit {}). {}".format(
                result.returncode, details[-1200:]
            )
        )


def ensure_backend(progress=lambda _message: None):
    if platform.system() != "Darwin":
        raise BootstrapError("This controller bridge currently requires macOS.")
    if shutil.which("clang") is None:
        raise BootstrapError(
            "Apple's command-line developer tools are required. Install them with "
            "`xcode-select --install`, then reopen the app."
        )

    cargo = find_cargo()
    if cargo is None:
        _install_rust(progress)
        cargo = find_cargo(
            os.environ.get("PATH", "") + os.pathsep + str(Path.home() / ".cargo" / "bin")
        )
    if cargo is None:
        raise BootstrapError(
            "Rust installed, but Cargo was not found. Restart the app so it can "
            "refresh the user toolchain path."
        )

    progress("Building the controller bridge…")
    environment = os.environ.copy()
    environment["PATH"] = str(cargo.parent) + os.pathsep + environment.get("PATH", "")
    try:
        result = subprocess.run(
            [
                str(cargo),
                "build",
                "--locked",
                "--manifest-path",
                str(MANIFEST),
            ],
            cwd=str(ROOT),
            env=environment,
            check=False,
            capture_output=True,
            text=True,
            timeout=900,
        )
    except (OSError, subprocess.SubprocessError) as exc:
        raise BootstrapError("Could not build the controller bridge: {}".format(exc)) from exc

    if result.returncode:
        details = (result.stderr or result.stdout).strip()
        raise BootstrapError(
            "Controller bridge build failed (exit {}). {}".format(
                result.returncode, details[-1600:]
            )
        )
    if not BACKEND.is_file():
        raise BootstrapError("Build finished, but the controller backend was not created.")
    return BACKEND
