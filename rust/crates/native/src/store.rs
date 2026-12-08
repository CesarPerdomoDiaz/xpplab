use crate::runtime::{Compiled, Reply};
use std::collections::BTreeMap;
use std::sync::atomic::AtomicBool;
use std::sync::{Arc, LazyLock, Mutex, OnceLock};

pub struct Request {
    pub model: Arc<Compiled>,
    pub cancelled: AtomicBool,
    pub started: AtomicBool,
    pub reply: OnceLock<Reply>,
}

pub enum Object {
    Model(Arc<Compiled>),
    Request(Request),
    Error(Reply),
    Document(Mutex<xpplab_core::source::SourceDocument>, Reply),
    Snapshot(OnceLock<Reply>),
}

impl Object {
    pub fn reply(&self) -> Option<&Reply> {
        match self {
            Self::Model(model) => Some(&model.info),
            Self::Request(req) => req.reply.get(),
            Self::Error(error) | Self::Document(_, error) => Some(error),
            Self::Snapshot(cell) => cell.get(),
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
