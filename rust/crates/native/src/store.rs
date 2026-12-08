use crate::runtime::{Compiled, Reply};
use std::collections::BTreeMap;
use std::sync::atomic::{AtomicBool, AtomicUsize, Ordering};
use std::sync::{Arc, LazyLock, Mutex, OnceLock};

pub struct Request {
    pub model: Arc<Compiled>,
    pub cancelled: AtomicBool,
    pub started: AtomicBool,
    pub reply: OnceLock<Reply>,
    pub result_bytes: OnceLock<ResultBytes>,
}

/// Held until the last in-flight Arc releases the object, including during
/// a concurrent copy/release. Reserve before parsing or producing a snapshot.
pub struct Permit(&'static AtomicUsize);
impl Permit {
    fn take(counter: &'static AtomicUsize, limit: usize) -> Option<Self> {
        counter
            .fetch_update(Ordering::AcqRel, Ordering::Acquire, |n| {
                (n < limit).then_some(n + 1)
            })
            .ok()?;
        Some(Self(counter))
    }
    pub fn document() -> Option<Self> {
        static COUNT: AtomicUsize = AtomicUsize::new(0);
        Self::take(&COUNT, 16)
    }
    pub fn computation() -> Option<Self> {
        static COUNT: AtomicUsize = AtomicUsize::new(0);
        Self::take(&COUNT, 8)
    }
    pub fn snapshot() -> Option<Self> {
        static COUNT: AtomicUsize = AtomicUsize::new(0);
        Self::take(&COUNT, 32)
    }
}
impl Drop for Permit {
    fn drop(&mut self) {
        self.0.fetch_sub(1, Ordering::AcqRel);
    }
}

pub struct ResultBytes {
    used: &'static AtomicUsize,
    bytes: usize,
}
impl ResultBytes {
    pub fn reserve(bytes: usize) -> Option<Self> {
        static USED: AtomicUsize = AtomicUsize::new(0);
        Self::take(&USED, bytes, 128 * 1024 * 1024)
    }
    fn take(used: &'static AtomicUsize, bytes: usize, limit: usize) -> Option<Self> {
        used.fetch_update(Ordering::AcqRel, Ordering::Acquire, |n| {
            n.checked_add(bytes).filter(|v| *v <= limit)
        })
        .ok()?;
        Some(Self { used, bytes })
    }
}
impl Drop for ResultBytes {
    fn drop(&mut self) {
        self.used.fetch_sub(self.bytes, Ordering::AcqRel);
    }
}

pub enum Object {
    Model(Arc<Compiled>),
    Request(Request),
    Error(Reply),
    Document {
        lock: Mutex<xpplab_core::source::SourceDocument>,
        info: Reply,
        _permit: Permit,
    },
    Snapshot {
        cell: OnceLock<Reply>,
        _permit: Permit,
    },
}

impl Object {
    pub fn reply(&self) -> Option<&Reply> {
        match self {
            Self::Model(model) => Some(&model.info),
            Self::Request(req) => req.reply.get(),
            Self::Error(error) | Self::Document { info: error, .. } => Some(error),
            Self::Snapshot { cell, .. } => cell.get(),
        }
    }
}

struct Table {
    next: u64,
    objects: BTreeMap<u64, Arc<Object>>,
}

static TABLE: LazyLock<Mutex<Table>> = LazyLock::new(|| {
    Mutex::new(Table {
        next: 1,
        objects: BTreeMap::new(),
    })
});

pub fn insert(object: Object) -> u64 {
    let mut table = TABLE.lock().unwrap_or_else(|e| e.into_inner());
    if table.objects.len() >= 1024 || table.next == u64::MAX {
        return 0;
    }
    let id = table.next;
    table.next += 1;
    table.objects.insert(id, Arc::new(object));
    id
}

pub fn get(id: u64) -> Option<Arc<Object>> {
    TABLE
        .lock()
        .unwrap_or_else(|e| e.into_inner())
        .objects
        .get(&id)
        .cloned()
}

pub fn remove(id: u64) -> bool {
    let object = TABLE
        .lock()
        .unwrap_or_else(|e| e.into_inner())
        .objects
        .remove(&id);
    object.is_some()
}

#[cfg(test)]
mod budget_test {
    use super::*;
    #[test]
    fn retained_results_share_exact_capacity_and_return_it() {
        static USED: AtomicUsize = AtomicUsize::new(0);
        let a = ResultBytes::take(&USED, 7, 10).unwrap();
        assert!(ResultBytes::take(&USED, 4, 10).is_none());
        let b = ResultBytes::take(&USED, 3, 10).unwrap();
        drop(a);
        assert!(ResultBytes::take(&USED, 7, 10).is_some());
        drop(b);
        assert_eq!(USED.load(Ordering::Acquire), 0);
    }
}
