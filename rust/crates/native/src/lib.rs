//! Versioned native application interface. The audited pointer boundary is in ffi.
#![deny(unsafe_op_in_unsafe_fn)]
mod document;
mod ffi;
mod runtime;
mod store;
