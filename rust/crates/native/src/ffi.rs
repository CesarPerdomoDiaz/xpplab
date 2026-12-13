//! All raw memory access lives here. See include/xpplab_native.h for the foreign caller contract.
use crate::runtime::{self, Compiled, Reply};
use crate::store::{self, Object, Request};
use std::panic::{catch_unwind, AssertUnwindSafe};
use std::sync::atomic::{AtomicBool, Ordering};
use std::sync::{Arc, OnceLock};

fn boundary<T>(failure: T, f: impl FnOnce() -> T) -> T {
    catch_unwind(AssertUnwindSafe(f)).unwrap_or(failure)
}

unsafe fn bytes<'a>(p: *const u8, len: usize, max: usize) -> Result<&'a [u8], &'static str> {
    if len == 0 {
        return Ok(&[]);
    }
    if p.is_null() || len > max {
        return Err("null or oversized native input");
    }
    // SAFETY: the foreign caller lends len initialized, immutable readable bytes for this call.
    Ok(unsafe { std::slice::from_raw_parts(p, len) })
}

unsafe fn input<'a>(p: *const u8, len: usize, max: usize) -> Result<&'a str, &'static str> {
    // SAFETY: upheld by the exported synchronous buffer contract.
    std::str::from_utf8(unsafe { bytes(p, len, max)? }).map_err(|_| "native input must be UTF-8")
}

#[unsafe(no_mangle)]
pub extern "C" fn xpr_version() -> u32 {
    1
}

#[unsafe(no_mangle)]
pub unsafe extern "C" fn xpr_model(p: *const u8, len: usize) -> u64 {
    // SAFETY: this wrapper passes the caller's borrowed source unchanged and no resources.
    unsafe { xpr_model_resources(p, len, 0, std::ptr::null(), 0) }
}

#[unsafe(no_mangle)]
pub unsafe extern "C" fn xpr_model_resources(
    p: *const u8,
    len: usize,
    mode: u32,
    resources: *const u8,
    size: usize,
) -> u64 {
    boundary(0, || {
        // SAFETY: the exported API accepts a borrowed source buffer as documented.
        let compiled = unsafe { input(p, len, xpplab_core::MAX_SOURCE_BYTES) }
            .map_err(str::to_owned)
            .and_then(|source| {
                // SAFETY: second borrowed buffer has the same documented, call-scoped lifetime.
                let data =
                    unsafe { input(resources, size, 512 * 1024 + 64) }.map_err(str::to_owned)?;
                Compiled::load(source, mode, data)
            });
        store::insert(match compiled {
            Ok(model) => Object::Model(Arc::new(model)),
            Err(error) => Object::Error(Reply::error(&error)),
        })
    })
}

#[unsafe(no_mangle)]
pub unsafe extern "C" fn xpr_document(p: *const u8, len: usize) -> u64 {
    use xpplab_core::source::{SourceDocument, MAX_BYTES};
    boundary(0, || {
        let Some(permit) = store::Permit::document() else {
            return 0;
        };
        // SAFETY: call-scoped, bounded caller input, copied by SourceDocument.
        let doc = unsafe { bytes(p, len, MAX_BYTES) }
            .map_err(str::to_owned)
            .and_then(|b| SourceDocument::read(b).map_err(|e| e.to_string()));
        store::insert(match doc {
            Ok(d) => Object::Document {
                lock: std::sync::Mutex::new(d),
                info: Reply::json(r#"{"revision":0,"backend":"rust"}"#.into()),
                _permit: permit,
            },
            Err(e) => Object::Error(Reply::error(&e)),
        })
    })
}

#[unsafe(no_mangle)]
pub unsafe extern "C" fn xpr_edit(document: u64, revision: u64, p: *const u8, len: usize) -> u64 {
    boundary(0, || {
        let owner = store::get(document);
        let Some(Object::Document { lock: mutex, .. }) = owner.as_deref() else {
            return 0;
        };
        // Reserve the reply slot before a mutation can commit.
        let Some(permit) = store::Permit::snapshot() else {
            return 0;
        };
        let id = store::insert(Object::Snapshot {
            cell: OnceLock::new(),
            _permit: permit,
        });
        let snapshot = store::get(id);
        let Some(Object::Snapshot { cell, .. }) = snapshot.as_deref() else {
            return 0;
        };
        let reply = boundary(Reply::error("panic in source operation"), || {
            // SAFETY: borrowed UTF-8 argument bytes live through this call.
            unsafe { input(p, len, 4096) }
                .map_err(str::to_owned)
                .and_then(|args| {
                    let mut doc = mutex.lock().map_err(|_| "source document is unavailable")?;
                    crate::document::edit(&mut doc, revision, args)
                })
                .unwrap_or_else(|e| Reply::error(&e))
        });
        let _ = cell.set(reply);
        id
    })
}

#[unsafe(no_mangle)]
pub extern "C" fn xpr_retain_model(model: u64) -> u64 {
    boundary(0, || match store::get(model).as_deref() {
        Some(Object::Model(m)) => store::insert(Object::Model(m.clone())),
        _ => 0,
    })
}

/// Atomically derive a new configured handle retaining compiled code/resources.
#[unsafe(no_mangle)]
pub unsafe extern "C" fn xpr_configure(model: u64, p: *const u8, len: usize) -> u64 {
    boundary(0, || {
        let owner = store::get(model);
        let Some(Object::Model(m)) = owner.as_deref() else {
            return 0;
        };
        // SAFETY: options follow the same bounded call-scoped contract as xpr_call.
        let result = unsafe { input(p, len, 32768) }
            .map_err(str::to_owned)
            .and_then(|args| m.configured(args));
        store::insert(match result {
            Ok(config) => Object::Model(Arc::new(config)),
            Err(e) => Object::Error(Reply::error(&e)),
        })
    })
}

#[unsafe(no_mangle)]
pub extern "C" fn xpr_prepare(model: u64) -> u64 {
    boundary(0, || match store::get(model).as_deref() {
        Some(Object::Model(m)) => store::insert(Object::Request(Request {
            model: m.clone(),
            cancelled: AtomicBool::new(false),
            started: AtomicBool::new(false),
            reply: OnceLock::new(),
            result_bytes: OnceLock::new(),
        })),
        _ => 0,
    })
}

#[unsafe(no_mangle)]
pub unsafe extern "C" fn xpr_call(request: u64, op: u32, p: *const u8, len: usize) -> i32 {
    boundary(-2, || {
        let owner = store::get(request);
        let Some(Object::Request(req)) = owner.as_deref() else {
            return -2;
        };
        if req.started.swap(true, Ordering::AcqRel) {
            return -2;
        }
        let reply = boundary(Reply::error("panic in native operation"), || {
            let _slot = if matches!(op, 2 | 7..=9) {
                let Some(slot) = store::Permit::computation() else {
                    return Reply::error("eight numerical requests are already computing");
                };
                Some(slot)
            } else {
                None
            };
            // SAFETY: options are a bounded UTF-8 buffer borrowed for the synchronous call.
            let result = unsafe { input(p, len, 32768) }
                .map_err(str::to_owned)
                .and_then(|args| runtime::execute(&req.model, op, args, &req.cancelled));
            let reply = result.unwrap_or_else(|e| Reply::error(&e));
            if reply.status >= 0 {
                let bytes = reply.metadata.capacity()
                    + reply.columns.capacity()
                    + reply.summary.capacity()
                    + reply
                        .blocks
                        .iter()
                        .map(|b| b.capacity() * size_of::<f64>())
                        .sum::<usize>();
                let Some(charge) = store::ResultBytes::reserve(bytes) else {
                    return Reply::error("retained numerical results exceed the shared 128 MiB budget; release earlier requests");
                };
                if req.result_bytes.set(charge).is_err() {
                    return Reply::error("request result was already reserved");
                }
            }
            reply
        });
        let status = reply.status;
        if req.reply.set(reply).is_err() {
            return -2;
        }
        status
    })
}

#[unsafe(no_mangle)]
pub extern "C" fn xpr_cancel(handle: u64) -> i32 {
    boundary(0, || match store::get(handle).as_deref() {
        Some(Object::Request(r)) if r.reply.get().is_none() => {
            r.cancelled.store(true, Ordering::Release);
            1
        }
        _ => 0,
    })
}

#[unsafe(no_mangle)]
pub extern "C" fn xpr_status(handle: u64) -> i32 {
    boundary(-2, || {
        store::get(handle)
            .and_then(|h| h.reply().map(|r| r.status))
            .unwrap_or(-2)
    })
}

#[unsafe(no_mangle)]
pub unsafe extern "C" fn xpr_copy(handle: u64, block: u32, dst: *mut u8, cap: usize) -> isize {
    boundary(-1, || {
        let owner = store::get(handle);
        let Some(r) = owner.as_ref().and_then(|o| o.reply()) else {
            return -1;
        };
        let (p, len) = match block {
            0 => (r.metadata.as_ptr(), r.metadata.len()),
            4 => (r.columns.as_ptr(), r.columns.len()),
            5 => (r.summary.as_ptr(), r.summary.len()),
            1..=3 => {
                let v = &r.blocks[block as usize - 1];
                (v.as_ptr().cast::<u8>(), std::mem::size_of_val(v.as_slice()))
            }
            _ => return -1,
        };
        if len > 0 && cap >= len && !dst.is_null() {
            // SAFETY: Arc pins the immutable reply for the copy, even if another thread
            // releases its handle. The caller owns cap writable nonoverlapping bytes.
            unsafe { std::ptr::copy_nonoverlapping(p, dst, len) };
        }
        len as isize
    })
}

#[unsafe(no_mangle)]
pub extern "C" fn xpr_release(handle: u64) -> i32 {
    boundary(0, || i32::from(store::remove(handle)))
}

#[cfg(test)]
mod tests {
    use super::*;

    fn model(source: &str) -> u64 {
        // SAFETY: immutable UTF-8 bytes live through the synchronous call.
        unsafe { xpr_model(source.as_ptr(), source.len()) }
    }

    #[test]
    fn owned_model_outlives_creator_and_copy_is_all_or_nothing() {
        let m = model("x'=2\ndone");
        let request = xpr_prepare(m);
        assert_ne!(request, 0);
        assert_eq!(xpr_status(request), -2);
        assert_eq!(xpr_prepare(request), 0);
        assert_eq!(xpr_release(m), 1);
        assert_eq!(xpr_prepare(m), 0);
        // SAFETY: null and zero is an empty option buffer. The output is a valid, exclusive f64.
        unsafe {
            assert_eq!(xpr_call(request, 1, std::ptr::null(), 0), 0);
            assert_eq!(xpr_call(request, 1, std::ptr::null(), 0), -2);
            let mut out = 0.25f64;
            let ptr = std::ptr::addr_of_mut!(out).cast::<u8>();
            assert_eq!(xpr_copy(request, 1, ptr, 7), 8);
            assert_eq!(out, 0.25);
            assert_eq!(xpr_copy(request, 1, ptr, 8), 8);
            assert_eq!(out, 2.);
            assert_eq!(xpr_copy(request, 9, ptr, 8), -1);
            assert_eq!(xpr_release(request), 1);
            assert_eq!(xpr_copy(request, 1, ptr, 8), -1);
        }
        assert_eq!(xpr_release(m), 0);
    }

    #[test]
    fn cancellation_and_bad_input_are_contained() {
        let m = model("x'=1\n@ dt=.1,total=.3\ndone");
        let req = xpr_prepare(m);
        assert_eq!(xpr_cancel(req), 1);
        // SAFETY: null/zero is empty. Null/nonzero fails before access.
        unsafe {
            assert_eq!(xpr_call(req, 2, std::ptr::null(), 0), 1);
            assert_eq!(xpr_copy(req, 1, std::ptr::null_mut(), 0), 0);
            let bad = xpr_model(std::ptr::null(), 1);
            assert_eq!(xpr_status(bad), -1);
            assert_eq!(xpr_release(bad), 1);
        }
        assert_eq!(xpr_cancel(req), 0);
        assert_eq!(xpr_release(req), 1);
        assert_eq!(xpr_release(m), 1);
        assert_eq!(boundary(99, || panic!("exercising panic containment")), 99);
    }

    #[test]
    fn editor_snapshot_survives_changes_and_release() {
        let src = b"par k=2\r\nx'=k\r\ndone\r\n\xff";
        // SAFETY: all input and output buffers below are live for each synchronous call.
        unsafe {
            let d = xpr_document(src.as_ptr(), src.len());
            assert_eq!(xpr_status(d), 0);
            let take = |rev: u64, command: &[u8]| xpr_edit(d, rev, command.as_ptr(), command.len());
            let old = take(0, b"snapshot");
            let changed = take(0, b"set\0parameter\0k\x003");
            assert_eq!(xpr_status(changed), 0);
            let stale = take(0, b"undo");
            assert_eq!(xpr_status(stale), -1);
            let undo = take(1, b"undo");
            assert_eq!(xpr_status(undo), 0);
            assert_eq!(xpr_release(d), 1);
            assert_eq!(take(0, b"snapshot"), 0);
            for h in [old, undo] {
                let mut out = vec![0; src.len()];
                assert_eq!(
                    xpr_copy(h, 4, out.as_mut_ptr(), out.len()),
                    src.len() as isize
                );
                assert_eq!(out, src);
            }
            for h in [old, changed, stale, undo] {
                assert_eq!(xpr_release(h), 1);
            }
        }
    }

    #[test]
    fn releasing_a_handle_cannot_invalidate_an_inflight_copy() {
        let m = model("x'=1\ndone");
        let req = xpr_prepare(m);
        // SAFETY: no option bytes; copy target is an exclusive local f64.
        unsafe {
            assert_eq!(xpr_call(req, 1, std::ptr::null(), 0), 0);
        }
        let barrier = std::sync::Barrier::new(2);
        std::thread::scope(|scope| {
            scope.spawn(|| {
                let mut value = 0f64;
                barrier.wait();
                for _ in 0..8 {
                    let size = unsafe { xpr_copy(req, 1, std::ptr::addr_of_mut!(value).cast(), 8) };
                    assert!(size == -1 || (size == 8 && value == 1.));
                }
            });
            barrier.wait();
            assert_eq!(xpr_release(req), 1);
        });
        assert_eq!(xpr_release(m), 1);
    }
}
