use std::env;
use std::path::PathBuf;
use std::process::Command;

fn run(command: &mut Command, description: &str) {
    let status = command
        .status()
        .unwrap_or_else(|error| panic!("could not run {}: {}", description, error));
    if !status.success() {
        panic!("{} failed with status {}", description, status);
    }
}

fn main() {
    if env::var("CARGO_CFG_TARGET_OS")
        .map(|target| target != "macos")
        .unwrap_or(true)
    {
        panic!("controller-bridge currently requires macOS");
    }

    let manifest_dir = PathBuf::from(env::var_os("CARGO_MANIFEST_DIR").unwrap());
    let output_dir = PathBuf::from(env::var_os("OUT_DIR").unwrap());
    let source = manifest_dir.join("../native/controller_bridge.m");
    let object = output_dir.join("controller_bridge.o");
    let archive = output_dir.join("libcontroller_bridge.a");

    println!("cargo:rerun-if-changed={}", source.display());
    run(
        Command::new("clang")
            .arg("-fobjc-arc")
            .arg("-c")
            .arg(&source)
            .arg("-o")
            .arg(&object),
        "compiling the macOS controller bridge",
    );
    run(
        Command::new("ar").arg("crus").arg(&archive).arg(&object),
        "archiving the macOS controller bridge",
    );

    println!("cargo:rustc-link-search=native={}", output_dir.display());
    println!("cargo:rustc-link-lib=static=controller_bridge");
    println!("cargo:rustc-link-lib=framework=GameController");
    println!("cargo:rustc-link-lib=framework=Foundation");
    println!("cargo:rustc-link-lib=framework=CoreGraphics");
    println!("cargo:rustc-link-lib=objc");
}
