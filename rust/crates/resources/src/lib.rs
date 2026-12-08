//! Read bounded direct children of an explicitly authorized, stable local directory.
#![forbid(unsafe_code)]
use std::fs::{File, OpenOptions};
use std::io::Read;
use std::path::Path;
use xpplab_core::{Model, MAX_SOURCE_BYTES};

/// The caller controls the root path and its ancestors for the duration of parsing.
/// Nested logical names are available separately through in-memory bundles.
pub fn parse_from_directory(source: &str, root: &Path) -> Result<Model, String> {
    if !root.is_absolute() {
        return Err("resource access requires an absolute directory".into());
    }
    let root = root.canonicalize().map_err(|e| e.to_string())?;
    if !root.is_dir() {
        return Err("authorized resource root must be a directory".into());
    }
    Model::parse_with_resolver(source, |name| {
        // Core validates each logical name before invoking this resolver.
        // Applications can provide hierarchical in-memory bundles through core.
        if name.contains('/') {
            return Err(format!(
                "resource '{name}' is outside the flat host resource namespace"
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
        // FILE_FLAG_OPEN_REPARSE_POINT opens the terminal reparse point itself.
        options.custom_flags(0x0020_0000);
    }
    #[cfg(all(target_os = "linux", any(target_arch = "x86_64", target_arch = "x86")))]
    {
        use std::os::unix::fs::OpenOptionsExt;
        // Linux x86 O_NOFOLLOW | O_NONBLOCK.
        options.custom_flags(0x20000 | 0x800);
    }
    #[cfg(target_os = "macos")]
    {
        use std::os::unix::fs::OpenOptionsExt;
        // Darwin O_NOFOLLOW | O_NONBLOCK.
        options.custom_flags(0x100 | 0x4);
    }
    #[cfg(not(any(
        windows,
        target_os = "macos",
        all(target_os = "linux", any(target_arch = "x86_64", target_arch = "x86"))
    )))]
    {
        let _ = path;
        Err(std::io::Error::new(
            std::io::ErrorKind::Unsupported,
            "no qualified no-follow directory reader for this host; use an in-memory bundle",
        ))
    }
    #[cfg(any(
        windows,
        target_os = "macos",
        all(target_os = "linux", any(target_arch = "x86_64", target_arch = "x86"))
    ))]
    options.open(path)
}
