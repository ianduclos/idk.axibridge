//! Links GEOS 3.13.1, statically, built from the official source release.
//!
//! Why this exact GEOS: shapely 2.1.2 (the reference, in `.venv`) ships GEOS
//! 3.13.1 (`libgeos_c` CAPI 1.19.2). Polygon results are GEOS's, vertex for
//! vertex, so the engine must call the same library version with the same
//! arguments. GEOS's own CMakeLists compiles with `-ffp-contract=off`, and the
//! wheel's dylib has no fused multiply-add instructions (checked with
//! `otool -tv | grep fmadd` = 0), so a source build with GEOS's own flags is
//! the same arithmetic; `parity.py --poly` proves it against the wheel.
//!
//! The build is cached in `target/geos/install-3.13.1/` (shared by debug,
//! release and test profiles; delete it to rebuild). The tarball is fetched
//! by `geos/fetch.sh` (checksum-verified) into `target/geos/`; nothing is
//! downloaded here. `AXENGINE_GEOS_PREFIX` points at another install of the
//! same version instead (it must contain `lib/libgeos_c.a` and `lib/libgeos.a`).
//!
//! Licence: GEOS is LGPL-2.1. See PORTING.md "GEOS" for what static linking
//! implies; that is a policy question for the owner, flagged, not decided.

use std::path::{Path, PathBuf};
use std::process::Command;

const GEOS_VERSION: &str = "3.13.1";
const GEOS_SHA256: &str = "df2c50503295f325e7c8d7b783aca8ba4773919cde984193850cf9e361dfd28c";

fn run(cmd: &mut Command) {
    let st = cmd.status().unwrap_or_else(|e| panic!("cannot run {cmd:?}: {e}"));
    assert!(st.success(), "failed: {cmd:?}");
}

fn build_geos(base: &Path, prefix: &Path) {
    let tarball = base.join(format!("geos-{GEOS_VERSION}.tar.bz2"));
    assert!(tarball.exists(),
            "GEOS source missing: run native/engine/geos/fetch.sh (expects {})", tarball.display());
    let out = Command::new("shasum").args(["-a", "256"]).arg(&tarball).output().expect("shasum");
    let sum = String::from_utf8_lossy(&out.stdout);
    assert!(sum.starts_with(GEOS_SHA256), "GEOS tarball checksum mismatch: {sum}");
    let src = base.join(format!("geos-{GEOS_VERSION}"));
    if !src.join("CMakeLists.txt").exists() {
        run(Command::new("tar").arg("xjf").arg(&tarball).arg("-C").arg(base));
    }
    let bdir = base.join(format!("build-{GEOS_VERSION}"));
    std::fs::create_dir_all(&bdir).unwrap();
    // The same configuration shapely's wheel build uses (ci/install_geos.sh:
    // Release, no tests), static instead of shared.
    run(Command::new("cmake").current_dir(&bdir).arg(&src).args([
        "-DCMAKE_BUILD_TYPE=Release",
        "-DBUILD_SHARED_LIBS=OFF",
        "-DBUILD_TESTING=OFF",
        "-DBUILD_BENCHMARKS=OFF",
        "-DBUILD_DOCUMENTATION=OFF",
        "-DBUILD_GEOSOP=OFF",
        "-DCMAKE_INSTALL_LIBDIR=lib",
        "-DCMAKE_POSITION_INDEPENDENT_CODE=ON",
    ]).arg(format!("-DCMAKE_INSTALL_PREFIX={}", prefix.display())));
    // few jobs: the machine is shared with other builds
    run(Command::new("cmake").current_dir(&bdir).args(["--build", ".", "--target", "install", "-j", "4"]));
}

fn main() {
    println!("cargo:rerun-if-changed=build.rs");
    println!("cargo:rerun-if-env-changed=AXENGINE_GEOS_PREFIX");
    println!("cargo:rerun-if-env-changed=AXENGINE_GEOS_DYLIB_DIR");
    // Diagnostic only: link a shared libgeos_c (e.g. the shapely wheel's,
    // through a folder holding a `libgeos_c.dylib` symlink to it; run with
    // DYLD_LIBRARY_PATH at the wheel's .dylibs). Separates "our GEOS build
    // differs" from "our calls differ" when a comparison fails.
    if let Some(d) = std::env::var_os("AXENGINE_GEOS_DYLIB_DIR") {
        println!("cargo:rustc-link-search=native={}", PathBuf::from(d).display());
        println!("cargo:rustc-link-lib=dylib=geos_c");
        return;
    }
    let prefix = match std::env::var_os("AXENGINE_GEOS_PREFIX") {
        Some(p) => PathBuf::from(p),
        None => {
            let base = PathBuf::from(std::env::var("CARGO_MANIFEST_DIR").unwrap()).join("target").join("geos");
            let prefix = base.join(format!("install-{GEOS_VERSION}"));
            if !prefix.join("lib").join("libgeos_c.a").exists() {
                std::fs::create_dir_all(&base).unwrap();
                build_geos(&base, &prefix);
            }
            prefix
        }
    };
    let lib = prefix.join("lib");
    println!("cargo:rustc-link-search=native={}", lib.display());
    println!("cargo:rustc-link-lib=static=geos_c");
    println!("cargo:rustc-link-lib=static=geos");
    if std::env::var("CARGO_CFG_TARGET_OS").as_deref() == Ok("macos") {
        println!("cargo:rustc-link-lib=c++");
    } else {
        println!("cargo:rustc-link-lib=stdc++");
    }
}
