use std::{env, process::Command};
fn main() {
    let out = env::var("OUT_DIR").unwrap();
    println!("cargo:rerun-if-changed=native");
    assert!(Command::new("g++")
        .args([
            "-std=c++17",
            "-O3",
            "-fno-math-errno",
            "-Wall",
            "-Wextra",
            "-fPIC",
            "-c",
            "native/engine.cpp",
            "-o",
            &format!("{out}/engine.o")
        ])
        .status()
        .unwrap()
        .success());
    println!("cargo:rustc-link-arg={out}/engine.o");
    for lib in [
        "stdc++",
        ":libSDL2-2.0.so.0",
        ":libGL.so.1",
        ":libEGL.so.1",
        ":libcairo.so.2",
        "z",
        "m",
    ] {
        println!("cargo:rustc-link-arg=-l{lib}");
    }
}
