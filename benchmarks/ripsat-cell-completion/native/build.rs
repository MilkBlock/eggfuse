fn main() {
    pyo3_build_config::add_extension_module_link_args();
    // Apple Silicon supports chained fixups from macOS 11. The legacy binding
    // layout produced by Xcode 27 can contain a misaligned LINKEDIT string pool.
    if std::env::var("CARGO_CFG_TARGET_OS").as_deref() == Ok("macos")
        && std::env::var("CARGO_CFG_TARGET_ARCH").as_deref() == Ok("aarch64")
    {
        println!("cargo:rustc-link-arg-cdylib=-Wl,-fixup_chains");
    }
}
