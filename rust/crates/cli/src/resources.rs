//! The CLI consults its opt-in directory only at the host boundary.
use std::path::Path;
use xpplab_core::Model;

pub(super) fn model(source: &str) -> Result<Model, String> {
    match std::env::var_os("XPPLAB_RUST_RESOURCE_DIR") {
        Some(root) => xpplab_resources::parse_from_directory(source, Path::new(&root)),
        None => Model::parse(source).map_err(|e| e.to_string()),
    }
}
