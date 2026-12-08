//! Opt-in host resource access. The ordinary core parser takes an in-memory bundle.
use std::fs::{File, OpenOptions};
use std::io::Read;
use std::path::Path;
use xpplab_core::{Model, MAX_SOURCE_BYTES};

pub(super) fn model(source: &str) -> Result<Model, String> {
    let Some(directory) = std::env::var_os("XPPLAB_RUST_RESOURCE_DIR") else {
        return Model::parse(source).map_err(|e| e.to_string());
    };
    let root = Path::new(&directory);
    if !root.is_absolute() {
        return Err("XPPLAB_RUST_RESOURCE_DIR requires an absolute directory".into());
    }
    let root = root.canonicalize().map_err(|e| e.to_string())?;
    if !root.is_dir() {
        return Err("authorized resource root must be a directory".into());
    }
    Model::parse_with_resolver(source, |name| {
        // Only direct children of the authorized directory are opened by the CLI.
        // Applications can provide hierarchical in-memory bundles through core.
        if name.contains('/') {
            return Err(format!(
                "resource '{name}' is outside the flat CLI resource namespace"
            ));
        }
        let stem = name.split('.').next().unwrap_or("").to_ascii_uppercase();
        if matches!(stem.as_str(), "CON" | "PRN" | "AUX" | "NUL")
            || (stem.len() == 4
                && (stem.starts_with("COM") || stem.starts_with("LPT"))
                && stem.as_bytes()[3].is_ascii_digit())
        {
            return Err("unsupported device name in resource request".into());
        }
        let path = root.join(name);
        let info = std::fs::symlink_metadata(&path).map_err(|e| e.to_string())?;
        if !info.is_file() || info.file_type().is_symlink() {
            return Err(format!("resource '{name}' must be a regular file"));
        }
        let file = open(&path).map_err(|e| e.to_string())?;
        let info = file.metadata().map_err(|e| e.to_string())?;
        #[cfg(windows)]
        {
            use std::os::windows::fs::MetadataExt;
            if info.file_attributes() & 0x400 != 0 {
                return Err("reparse-point resources are not allowed".into());
            }
        }
        if !info.is_file() || info.len() > MAX_SOURCE_BYTES as u64 {
            return Err("invalid resource type or size".into());
        }
        let mut contents = String::new();
        file.take(MAX_SOURCE_BYTES as u64 + 1)
            .read_to_string(&mut contents)
            .map_err(|e| e.to_string())?;
        Ok(contents)
    })
    .map_err(|e| e.to_string())
}
fn open(path: &Path) -> std::io::Result<File> {
    let mut options = OpenOptions::new();
    options.read(true);
    #[cfg(windows)]
    {
        use std::os::windows::fs::OpenOptionsExt;
        options.custom_flags(0x0020_0000);
    }
    #[cfg(target_os = "linux")]
    {
        use std::os::unix::fs::OpenOptionsExt;
        options.custom_flags(0x20000 | 0x800);
    }
    #[cfg(target_os = "macos")]
    {
        use std::os::unix::fs::OpenOptionsExt;
        options.custom_flags(0x100 | 0x4);
    }
    options.open(path)
}
