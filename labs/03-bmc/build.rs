use std::env;
use std::fs;
use std::path::{Path, PathBuf};
use std::process::Command;

fn build_with_cmake(c_dir: &Path, out_dir: &Path) -> Option<PathBuf> {
    let build_dir = out_dir.join("cmake-c-poll");
    let lib_out = build_dir.join("out");
    let status_cfg = Command::new("cmake")
        .arg("-S")
        .arg(c_dir)
        .arg("-B")
        .arg(&build_dir)
        .status()
        .ok()?;
    if !status_cfg.success() {
        return None;
    }
    let status_bld = Command::new("cmake")
        .arg("--build")
        .arg(&build_dir)
        .arg("--config")
        .arg("Release")
        .status()
        .ok()?;
    if !status_bld.success() {
        return None;
    }
    Some(lib_out)
}

fn build_with_direct_cc(c_file: &Path, out_dir: &Path, target_os: &str, target_env: &str) -> PathBuf {
    let lib_out = out_dir.join("direct-c-poll");
    let _ = fs::create_dir_all(&lib_out);
    if target_os == "windows" && target_env == "msvc" {
        let dll = lib_out.join("c_poll.dll");
        let imp = lib_out.join("c_poll.lib");
        let status = Command::new("cl.exe")
            .arg("/nologo")
            .arg("/O2")
            .arg("/LD")
            .arg(c_file)
            .arg(format!("/Fe:{}", dll.display()))
            .arg("/link")
            .arg(format!("/IMPLIB:{}", imp.display()))
            .current_dir(&lib_out)
            .status()
            .expect("failed to invoke cl.exe for c_poll.dll");
        assert!(status.success(), "cl.exe failed to build c_poll.dll");
    } else if target_os == "windows" {
        let dll = lib_out.join("c_poll.dll");
        let imp = lib_out.join("libc_poll.dll.a");
        let status = Command::new("gcc")
            .arg("-O2")
            .arg("-shared")
            .arg(c_file)
            .arg("-o")
            .arg(&dll)
            .arg(format!("-Wl,--out-implib,{}", imp.display()))
            .status()
            .expect("failed to invoke gcc for c_poll.dll");
        assert!(status.success(), "gcc failed to build c_poll.dll");
    } else if target_os == "macos" {
        let dylib = lib_out.join("libc_poll.dylib");
        let status = Command::new("cc")
            .arg("-O2")
            .arg("-dynamiclib")
            .arg(c_file)
            .arg("-Wl,-install_name,@rpath/libc_poll.dylib")
            .arg("-o")
            .arg(&dylib)
            .status()
            .expect("failed to invoke cc for libc_poll.dylib");
        assert!(status.success(), "cc failed to build libc_poll.dylib");
    } else {
        let so = lib_out.join("libc_poll.so");
        let status = Command::new("cc")
            .arg("-O2")
            .arg("-shared")
            .arg("-fPIC")
            .arg(c_file)
            .arg("-o")
            .arg(&so)
            .status()
            .expect("failed to invoke cc for libc_poll.so");
        assert!(status.success(), "cc failed to build libc_poll.so");
    }
    lib_out
}

fn copy_windows_dll_next_to_deps(lib_out: &Path, out_dir: &Path) {
    let dll = lib_out.join("c_poll.dll");
    if !dll.is_file() {
        return;
    }
    // out_dir is <target-dir>/<profile>/build/<pkg-hash>/out -> ancestor(3) is <target-dir>/<profile>
    if let Some(profile_dir) = out_dir.ancestors().nth(3) {
        let _ = fs::copy(&dll, profile_dir.join("c_poll.dll"));
        let deps_dir = profile_dir.join("deps");
        if deps_dir.is_dir() {
            let _ = fs::copy(&dll, deps_dir.join("c_poll.dll"));
        }
    }
}

fn main() {
    let manifest_dir = PathBuf::from(env::var("CARGO_MANIFEST_DIR").expect("CARGO_MANIFEST_DIR"));
    let c_dir = manifest_dir.join("c");
    let c_file = c_dir.join("c_poll.c");
    println!("cargo:rerun-if-changed={}", c_file.display());
    println!("cargo:rerun-if-changed={}", c_dir.join("CMakeLists.txt").display());

    // Under Kani (`--cfg=kani`), GOTO linking is handled by `goto-cc` + `cargo kani -Z c-ffi --c-lib`.
    if env::var_os("CARGO_CFG_KANI").is_some() {
        return;
    }

    let out_dir = PathBuf::from(env::var("OUT_DIR").expect("OUT_DIR"));
    let target_os = env::var("CARGO_CFG_TARGET_OS").unwrap_or_default();
    let target_env = env::var("CARGO_CFG_TARGET_ENV").unwrap_or_default();

    let lib_out = build_with_cmake(&c_dir, &out_dir)
        .unwrap_or_else(|| build_with_direct_cc(&c_file, &out_dir, &target_os, &target_env));

    println!("cargo:rustc-link-search=native={}", lib_out.display());
    println!("cargo:rustc-link-lib=dylib=c_poll");

    if target_os == "windows" {
        copy_windows_dll_next_to_deps(&lib_out, &out_dir);
        let cur_path = env::var("PATH").unwrap_or_default();
        println!("cargo:rustc-env=PATH={};{}", lib_out.display(), cur_path);
    } else {
        println!("cargo:rustc-link-arg=-Wl,-rpath,{}", lib_out.display());
    }
}
