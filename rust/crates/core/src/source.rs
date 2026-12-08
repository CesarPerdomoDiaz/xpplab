//! Lossless byte-oriented editing. Every item covers a contiguous portion of the
//! original file. Unsupported multiline syntax conservatively owns the remaining
//! bytes. Editing an earlier scalar field never requires executing the model.
use crate::Error;
use std::ops::Range;

pub const MAX_BYTES: usize = 2 * 1024 * 1024;
const MAX_ITEMS: usize = 32_768;
const MAX_HISTORY: usize = 32;
const MAX_HISTORY_BYTES: usize = 8 * 1024 * 1024;

#[derive(Clone, Copy, PartialEq, Eq, Debug)]
pub enum Kind {
    Comment,
    Blank,
    Parameter,
    Initial,
    Setting,
    State,
    Fixed,
    Auxiliary,
    Done,
    Opaque,
    Trailer,
}

#[derive(Clone, Debug)]
pub struct Field {
    pub name: Range<usize>,
    pub value: Range<usize>,
}

#[derive(Clone, Debug)]
pub struct Item {
    pub span: Range<usize>,
    pub kind: Kind,
    pub fields: Vec<Field>,
}

fn trim(b: &[u8], mut r: Range<usize>) -> Range<usize> {
    while r.start < r.end && b[r.start].is_ascii_whitespace() {
        r.start += 1;
    }
    while r.start < r.end && b[r.end - 1].is_ascii_whitespace() {
        r.end -= 1;
    }
    r
}
fn letter(b: u8) -> bool {
    b.is_ascii_alphabetic()
}
fn word(b: u8) -> bool {
    b.is_ascii_alphanumeric() || b == b'_'
}
fn identifier(b: &[u8]) -> bool {
    !b.is_empty() && b.len() <= 10 && letter(b[0]) && b.iter().copied().all(word)
}

fn assignments(b: &[u8], mut at: usize, end: usize) -> Option<Vec<Field>> {
    let mut fields = Vec::new();
    while at < end {
        let start = at;
        while at < end && word(b[at]) {
            at += 1;
        }
        if !identifier(&b[start..at]) {
            return None;
        }
        let name = start..at;
        while at < end && b[at].is_ascii_whitespace() {
            at += 1;
        }
        if at == end || b[at] != b'=' {
            return None;
        }
        at += 1;
        while at < end && b[at].is_ascii_whitespace() {
            at += 1;
        }
        let start = at;
        while at < end && !b[at].is_ascii_whitespace() && b[at] != b',' {
            at += 1;
        }
        if start == at {
            return None;
        }
        fields.push(Field {
            name,
            value: start..at,
        });
        while at < end && b[at].is_ascii_whitespace() {
            at += 1;
        }
        if at < end && b[at] == b',' {
            at += 1;
            while at < end && b[at].is_ascii_whitespace() {
                at += 1;
            }
            if at == end {
                return None;
            }
        }
    }
    (!fields.is_empty()).then_some(fields)
}

fn classify(b: &[u8], r: Range<usize>) -> (Kind, Vec<Field>) {
    let empty = |k| (k, Vec::new());
    let line = &b[r.clone()];
    if line.is_empty() {
        return empty(Kind::Blank);
    }
    if line.starts_with(b"#") {
        let body = trim(b, r.start + 1..r.end);
        if b[body]
            .get(..7)
            .is_some_and(|s| s.eq_ignore_ascii_case(b"include"))
        {
            return empty(Kind::Opaque);
        }
        return empty(Kind::Comment);
    }
    if line.eq_ignore_ascii_case(b"done") {
        return empty(Kind::Done);
    }
    if !line.is_ascii()
        || line
            .iter()
            .any(|v| matches!(v, b'\\' | b'#' | b'"' | b';' | 0))
    {
        return empty(Kind::Opaque);
    }
    let prefix = line.iter().take_while(|v| letter(**v)).count();
    let lead = &line[..prefix];
    let sep = line.get(prefix).is_some_and(u8::is_ascii_whitespace);
    let is = |names: &[&[u8]]| sep && names.iter().any(|v| lead.eq_ignore_ascii_case(v));
    let kind = if is(&[b"par", b"param", b"params", b"parameter", b"parameters"]) {
        Some(Kind::Parameter)
    } else if is(&[b"init", b"initial"]) {
        Some(Kind::Initial)
    } else if line[0] == b'@' {
        Some(Kind::Setting)
    } else {
        None
    };
    if let Some(kind) = kind {
        let body = trim(
            b,
            r.start + if kind == Kind::Setting { 1 } else { prefix }..r.end,
        );
        return assignments(b, body.start, body.end)
            .map_or_else(|| empty(Kind::Opaque), |f| (kind, f));
    }
    let Some(eq) = line.iter().position(|v| *v == b'=').map(|p| p + r.start) else {
        return empty(Kind::Opaque);
    };
    let lhs = trim(b, r.start..eq);
    let value = trim(b, eq + 1..r.end);
    if value.is_empty() {
        return empty(Kind::Opaque);
    }
    let (kind, name) = if b[lhs.clone()].ends_with(b"'") {
        (Kind::State, trim(b, lhs.start..lhs.end - 1))
    } else if b[lhs.clone()].ends_with(b"(0)") {
        (Kind::Initial, trim(b, lhs.start..lhs.end - 3))
    } else if is(&[b"aux"]) {
        (Kind::Auxiliary, trim(b, r.start + prefix..eq))
    } else {
        (Kind::Fixed, lhs)
    };
    if !identifier(&b[name.clone()]) {
        return empty(Kind::Opaque);
    }
    (kind, vec![Field { name, value }])
}

fn parse(bytes: &[u8]) -> Result<Vec<Item>, Error> {
    if bytes.len() > MAX_BYTES {
        return Err(Error::new("source editor byte limit exceeded"));
    }
    let mut items = Vec::new();
    let mut start = 0;
    while start < bytes.len() {
        if items.len() >= MAX_ITEMS {
            return Err(Error::new("source editor item limit exceeded"));
        }
        let end = bytes[start..]
            .iter()
            .position(|v| *v == b'\n')
            .map_or(bytes.len(), |i| start + i + 1);
        let (kind, fields) = classify(bytes, trim(bytes, start..end));
        if kind == Kind::Opaque {
            items.push(Item {
                span: start..bytes.len(),
                kind,
                fields,
            });
            break;
        }
        items.push(Item {
            span: start..end,
            kind,
            fields,
        });
        if kind == Kind::Done {
            if end < bytes.len() {
                items.push(Item {
                    span: end..bytes.len(),
                    kind: Kind::Trailer,
                    fields: vec![],
                });
            }
            break;
        }
        start = end;
    }
    Ok(items)
}

#[derive(Debug)]
pub struct SourceDocument {
    bytes: Vec<u8>,
    items: Vec<Item>,
    revision: u64,
    undo: Vec<Vec<u8>>,
    redo: Vec<Vec<u8>>,
}
impl SourceDocument {
    pub fn read(bytes: &[u8]) -> Result<Self, Error> {
        Ok(Self {
            items: parse(bytes)?,
            bytes: bytes.to_vec(),
            revision: 0,
            undo: vec![],
            redo: vec![],
        })
    }
    pub fn bytes(&self) -> &[u8] {
        &self.bytes
    }
    pub fn items(&self) -> &[Item] {
        &self.items
    }
    pub fn revision(&self) -> u64 {
        self.revision
    }
    fn check(&self, revision: u64) -> Result<(), Error> {
        if self.revision != revision || revision == u64::MAX {
            return Err(Error::new("stale or exhausted source revision"));
        }
        Ok(())
    }
    fn replace(
        &mut self,
        revision: u64,
        mut edits: Vec<(Range<usize>, Vec<u8>)>,
        check_model: bool,
    ) -> Result<(), Error> {
        self.check(revision)?;
        edits.sort_by_key(|(r, _)| r.start);
        let mut bytes = Vec::new();
        let mut end = 0;
        for (r, value) in edits {
            if r.start < end || r.start > r.end || r.end > self.bytes.len() {
                return Err(Error::new("overlapping or invalid edit spans"));
            }
            bytes.extend_from_slice(&self.bytes[end..r.start]);
            bytes.extend(value);
            end = r.end;
        }
        bytes.extend_from_slice(&self.bytes[end..]);
        let items = parse(&bytes)?;
        if check_model {
            let prefix = items
                .iter()
                .find(|i| i.kind == Kind::Trailer)
                .map_or(bytes.len(), |i| i.span.start);
            crate::Model::parse(
                std::str::from_utf8(&bytes[..prefix])
                    .map_err(|_| Error::new("edited source is not UTF-8"))?,
            )?;
        }
        if self.bytes == bytes {
            return Ok(());
        }
        self.redo.clear();
        self.undo.push(std::mem::replace(&mut self.bytes, bytes));
        while self.undo.len() > MAX_HISTORY
            || self.undo.iter().map(Vec::len).sum::<usize>() > MAX_HISTORY_BYTES
        {
            self.undo.remove(0);
        }
        self.items = items;
        self.revision += 1;
        Ok(())
    }
    pub fn undo(&mut self, revision: u64) -> Result<(), Error> {
        self.check(revision)?;
        let bytes = self
            .undo
            .last()
            .ok_or_else(|| Error::new("no source edit to undo"))?;
        let items = parse(bytes)?;
        let bytes = self.undo.pop().unwrap();
        self.redo.push(std::mem::replace(&mut self.bytes, bytes));
        self.items = items;
        self.revision += 1;
        Ok(())
    }
    pub fn redo(&mut self, revision: u64) -> Result<(), Error> {
        self.check(revision)?;
        let bytes = self
            .redo
            .last()
            .ok_or_else(|| Error::new("no source edit to redo"))?;
        let items = parse(bytes)?;
        let bytes = self.redo.pop().unwrap();
        self.undo.push(std::mem::replace(&mut self.bytes, bytes));
        self.items = items;
        self.revision += 1;
        Ok(())
    }
    /// Edit one named scalar in the recognized prefix, preserving all other bytes.
    pub fn set_number(
        &mut self,
        revision: u64,
        kind: Kind,
        name: &str,
        value: f64,
    ) -> Result<(), Error> {
        if !matches!(kind, Kind::Parameter | Kind::Initial | Kind::Setting) || !value.is_finite() {
            return Err(Error::new(
                "expected a scalar parameter, initial value or numerical setting",
            ));
        }
        if kind == Kind::Setting
            && ![
                "dt", "total", "t0", "trans", "njmp", "nout", "bound", "maxstor", "tol", "atol",
                "dtmin", "dtmax", "delay", "seed",
            ]
            .contains(&name.to_ascii_lowercase().as_str())
        {
            return Err(Error::new("unknown numerical setting"));
        }
        let mut fields = self
            .items
            .iter()
            .filter(|i| i.kind == kind)
            .flat_map(|i| &i.fields)
            .filter(|f| self.bytes[f.name.clone()].eq_ignore_ascii_case(name.as_bytes()));
        let span = fields
            .next()
            .ok_or_else(|| Error::new("field unavailable in recognized declarations"))?
            .value
            .clone();
        if fields.next().is_some() {
            return Err(Error::new("ambiguous repeated field"));
        }
        self.replace(
            revision,
            vec![(span, value.to_string().into_bytes())],
            false,
        )
    }
    /// Symbol-wide operations require a complete executable scalar namespace.
    /// The parser supplies the final reserved-name, collision and grammar checks.
    fn ordinary_model(&self) -> Result<(), Error> {
        if self.items.iter().any(|i| i.kind == Kind::Opaque) {
            return Err(Error::new(
                "opaque source may hide a declaration or reference",
            ));
        }
        let prefix = self
            .items
            .iter()
            .find(|i| i.kind == Kind::Trailer)
            .map_or(self.bytes.len(), |i| i.span.start);
        let source = std::str::from_utf8(&self.bytes[..prefix])
            .map_err(|_| Error::new("symbol editing requires UTF-8"))?;
        crate::Model::parse(source)?;
        Ok(())
    }
    fn symbol(&self, name: &str) -> Result<(usize, &Field), Error> {
        self.ordinary_model()?;
        let mut definitions = self
            .items
            .iter()
            .enumerate()
            .filter(|(_, i)| {
                matches!(
                    i.kind,
                    Kind::State | Kind::Fixed | Kind::Parameter | Kind::Auxiliary
                )
            })
            .flat_map(|(i, item)| item.fields.iter().map(move |f| (i, f)))
            .filter(|(_, f)| self.bytes[f.name.clone()].eq_ignore_ascii_case(name.as_bytes()));
        let found = definitions
            .next()
            .ok_or_else(|| Error::new("no editable symbol definition"))?;
        if definitions.next().is_some() {
            return Err(Error::new("ambiguous symbol"));
        }
        Ok(found)
    }
    pub fn references(&self, name: &str) -> Result<Vec<Range<usize>>, Error> {
        let (_, definition) = self.symbol(name)?;
        let mut refs = Vec::new();
        for item in &self.items {
            for f in &item.fields {
                if f.name != definition.name
                    && item.kind == Kind::Initial
                    && self.bytes[f.name.clone()].eq_ignore_ascii_case(name.as_bytes())
                {
                    refs.push(f.name.clone());
                }
                if item.kind == Kind::Setting {
                    let key = std::str::from_utf8(&self.bytes[f.name.clone()])
                        .unwrap()
                        .to_ascii_lowercase();
                    let value = &self.bytes[f.value.clone()];
                    if ["xp", "yp", "zp", "xplot", "yplot", "zplot"].contains(&key.as_str()) {
                        if value.eq_ignore_ascii_case(name.as_bytes()) {
                            refs.push(f.value.clone());
                        }
                    } else if key != "meth"
                        && std::str::from_utf8(value)
                            .ok()
                            .and_then(|s| s.parse::<f64>().ok())
                            .is_none()
                    {
                        return Err(Error::new("textual setting may refer to a symbol"));
                    }
                    continue;
                }
                let mut at = f.value.start;
                while at < f.value.end {
                    if self.bytes[at].is_ascii_digit() || self.bytes[at] == b'.' {
                        at += 1;
                        while at < f.value.end
                            && (self.bytes[at].is_ascii_digit() || self.bytes[at] == b'.')
                        {
                            at += 1;
                        }
                        if at < f.value.end && self.bytes[at].eq_ignore_ascii_case(&b'e') {
                            at += 1;
                            if at < f.value.end && matches!(self.bytes[at], b'+' | b'-') {
                                at += 1;
                            }
                            while at < f.value.end && self.bytes[at].is_ascii_digit() {
                                at += 1;
                            }
                        }
                        continue;
                    }
                    if !word(self.bytes[at]) {
                        at += 1;
                        continue;
                    }
                    let start = at;
                    while at < f.value.end && word(self.bytes[at]) {
                        at += 1;
                    }
                    if self.bytes[start..at].eq_ignore_ascii_case(name.as_bytes()) {
                        refs.push(start..at);
                    }
                }
            }
        }
        Ok(refs)
    }
    pub fn rename(&mut self, revision: u64, old: &str, new: &str) -> Result<(), Error> {
        if !identifier(new.as_bytes()) || crate::expression::reserved(&new.to_ascii_lowercase()) {
            return Err(Error::new("invalid new symbol name"));
        }
        let (_, f) = self.symbol(old)?;
        let mut spans = vec![f.name.clone()];
        spans.extend(self.references(old)?);
        if !old.eq_ignore_ascii_case(new) && self.symbol(new).is_ok() {
            return Err(Error::new("symbol name already exists"));
        }
        let edits = spans
            .into_iter()
            .map(|r| (r, new.as_bytes().to_vec()))
            .collect();
        self.replace(revision, edits, true)
    }
    /// Single-declaration removal refuses referenced symbols and grouped declarations.
    pub fn remove(&mut self, revision: u64, name: &str) -> Result<(), Error> {
        let (index, _) = self.symbol(name)?;
        let item = &self.items[index];
        if item.fields.len() != 1 || !self.references(name)?.is_empty() {
            return Err(Error::new("symbol has references or shares a declaration"));
        }
        if item.kind == Kind::State
            && self.items.iter().filter(|i| i.kind == Kind::State).count() == 1
        {
            return Err(Error::new("cannot remove the only differential state"));
        }
        self.replace(revision, vec![(item.span.clone(), vec![])], true)
    }
}
