//! Lossless byte-oriented editing. Every item covers a contiguous portion of the
//! original file. Unsupported multiline syntax conservatively owns the remaining
//! bytes. Editing an earlier scalar field never requires executing the model.
use crate::Error;
use std::ops::Range;

pub const MAX_BYTES: usize = 2 * 1024 * 1024;
const MAX_ITEMS: usize = 32_768;
const MAX_FIELDS: usize = 32_768;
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
fn setting_key(name: &[u8]) -> &[u8] {
    if name.eq_ignore_ascii_case(b"njmp") {
        b"nout"
    } else if name.eq_ignore_ascii_case(b"bounds") {
        b"bound"
    } else if name.eq_ignore_ascii_case(b"transient") {
        b"trans"
    } else {
        name
    }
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

fn classify(b: &[u8], start: usize, r: Range<usize>) -> (Kind, Vec<Field>) {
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
    if line.eq_ignore_ascii_case(b"done") || line.eq_ignore_ascii_case(b"d") {
        return empty(Kind::Done);
    }
    if line.len() >= 1024
        || !line.is_ascii()
        || line
            .iter()
            .any(|v| matches!(v, b'\\' | b'#' | b'"' | b';' | 0))
    {
        return empty(Kind::Opaque);
    }
    let prefix = line.iter().take_while(|v| letter(**v)).count();
    let lead = &line[..prefix];
    let sep = line.get(prefix) == Some(&b' ');
    let is = |names: &[&[u8]]| sep && names.iter().any(|v| lead.eq_ignore_ascii_case(v));
    let kind = if is(&[
        b"p",
        b"par",
        b"param",
        b"params",
        b"parameter",
        b"parameters",
    ]) {
        Some(Kind::Parameter)
    } else if is(&[b"i", b"init", b"initial"]) {
        Some(Kind::Initial)
    } else if line[0] == b'@' {
        // The reference reader recognizes @ in column one and splits options at
        // spaces and commas before looking for '='. Editing an ignored option
        // would falsely report that a numerical control had changed.
        if r.start != start
            || !line.starts_with(b"@ ")
            || line.len() >= 250
            || line[2..]
                .split(|c| matches!(c, b' ' | b','))
                .filter(|part| !part.is_empty())
                .any(|part| part.contains(&b'\t') || !part.contains(&b'='))
        {
            return empty(Kind::Opaque);
        }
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
    } else if b[lhs.clone()].len() > 4
        && b[lhs.start].eq_ignore_ascii_case(&b'd')
        && b[lhs.end - 3..lhs.end].eq_ignore_ascii_case(b"/dt")
    {
        (Kind::State, lhs.start + 1..lhs.end - 3)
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
    let mut field_count = 0;
    let mut start = 0;
    while start < bytes.len() {
        if items.len() >= MAX_ITEMS {
            return Err(Error::new("source editor item limit exceeded"));
        }
        let end = bytes[start..]
            .iter()
            .position(|v| *v == b'\n')
            .map_or(bytes.len(), |i| start + i + 1);
        let (kind, fields) = classify(bytes, start, trim(bytes, start..end));
        field_count += fields.len();
        if field_count > MAX_FIELDS {
            return Err(Error::new("source editor field limit exceeded"));
        }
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
                if items.len() >= MAX_ITEMS {
                    return Err(Error::new("source editor item limit exceeded"));
                }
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
        self.check(revision)?;
        if !matches!(kind, Kind::Parameter | Kind::Initial | Kind::Setting) || !value.is_finite() {
            return Err(Error::new(
                "expected a scalar parameter, initial value or numerical setting",
            ));
        }
        if kind == Kind::Setting {
            let valid = match name.to_ascii_lowercase().as_str() {
                "dt" => value != 0.,
                "total" | "trans" | "transient" => value >= 0.,
                "t0" => true,
                "nout" | "njmp" | "maxstor" => {
                    value.fract() == 0. && (1.0..=i32::MAX as f64).contains(&value)
                }
                "seed" => value.fract() == 0. && (1.0..i32::MAX as f64).contains(&value),
                "ddehist" => value == 0. || value == 1.,
                "bound" | "bounds" | "tol" | "atol" | "toler" | "atoler" | "dtmin" | "dtmax"
                | "delay" => value > 0.,
                _ => return Err(Error::new("unknown numerical setting")),
            };
            if !valid {
                return Err(Error::new("value outside numerical setting domain"));
            }
        }
        let mut fields = self
            .items
            .iter()
            .filter(|i| i.kind == kind)
            .flat_map(|i| i.fields.iter().map(move |f| (i, f)))
            .filter(|(_, f)| {
                let key = &self.bytes[f.name.clone()];
                let matches = if kind == Kind::Setting {
                    setting_key(key).eq_ignore_ascii_case(setting_key(name.as_bytes()))
                } else {
                    key.eq_ignore_ascii_case(name.as_bytes())
                };
                matches
                    && std::str::from_utf8(&self.bytes[f.value.clone()])
                        .ok()
                        .is_some_and(|s| crate::finite_literal(s).is_ok())
            });
        let (item, field) = fields
            .next()
            .ok_or_else(|| Error::new("numeric field unavailable in recognized declarations"))?;
        if fields.next().is_some() {
            return Err(Error::new("ambiguous repeated field"));
        }
        let mut literal =
            if kind == Kind::Setting && name.eq_ignore_ascii_case("ddehist") && value == 0. {
                "0".into()
            } else {
                value.to_string()
            };
        if literal.len() > 38 {
            literal = format!("{value:e}");
        }
        let line = &self.bytes[item.span.clone()];
        let line = line.strip_suffix(b"\n").unwrap_or(line);
        let line = line.strip_suffix(b"\r").unwrap_or(line);
        let max_length = if kind == Kind::Setting { 250 } else { 1024 };
        if line.len() - field.value.len() + literal.len() >= max_length {
            return Err(Error::new("edit would exceed the source line length limit"));
        }
        self.replace(
            revision,
            vec![(field.value.clone(), literal.into_bytes())],
            false,
        )
    }
    /// Insert one recognized scalar declaration immediately before the terminator.
    /// The new model must compile; a rejected candidate leaves the old bytes intact.
    pub fn insert(&mut self, revision: u64, declaration: &str) -> Result<(), Error> {
        self.check(revision)?;
        if declaration.len() >= 1024
            || declaration.bytes().any(|b| b == b'\n' || b == b'\r')
            || self.items.iter().any(|i| i.kind == Kind::Opaque)
        {
            return Err(Error::new(
                "insertion requires one recognized line and an unambiguous source",
            ));
        }
        let line = declaration.as_bytes();
        let kind = classify(line, 0, trim(line, 0..line.len())).0;
        if !matches!(
            kind,
            Kind::State
                | Kind::Fixed
                | Kind::Parameter
                | Kind::Initial
                | Kind::Setting
                | Kind::Auxiliary
        ) {
            return Err(Error::new("unsupported declaration for insertion"));
        }
        let at = self
            .items
            .iter()
            .find(|i| i.kind == Kind::Done)
            .map_or(self.bytes.len(), |i| i.span.start);
        let newline = if self
            .bytes
            .split_inclusive(|x| *x == b'\n')
            .find(|s| s.ends_with(b"\n"))
            .is_some_and(|s| s.ends_with(b"\r\n"))
        {
            &b"\r\n"[..]
        } else {
            &b"\n"[..]
        };
        let mut added = Vec::new();
        if at > 0 && self.bytes[at - 1] != b'\n' {
            added.extend_from_slice(newline);
        }
        added.extend_from_slice(line);
        added.extend_from_slice(newline);
        self.replace(revision, vec![(at..at, added)], true)
    }

    /// Replace the expression of one state, fixed variable or auxiliary. The
    /// compiler validates the candidate before history or source are changed.
    pub fn set_expression(
        &mut self,
        revision: u64,
        name: &str,
        expression: &str,
    ) -> Result<(), Error> {
        self.check(revision)?;
        if expression.trim().is_empty()
            || expression.len() >= 1024
            || !expression.is_ascii()
            || expression
                .bytes()
                .any(|b| b.is_ascii_control() || matches!(b, b'#' | b';' | b'"' | b'\\'))
        {
            return Err(Error::new("expected a single bounded scalar expression"));
        }
        let (index, field) = self.symbol(name)?;
        let item = &self.items[index];
        if !matches!(item.kind, Kind::State | Kind::Fixed | Kind::Auxiliary) {
            return Err(Error::new("expected a state, fixed variable or auxiliary"));
        }
        if item.span.len() - field.value.len() + expression.len() >= 1024 {
            return Err(Error::new("edited expression exceeds line length limit"));
        }
        self.replace(
            revision,
            vec![(field.value.clone(), expression.as_bytes().to_vec())],
            true,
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
                    let axis = matches!(key.as_bytes(), [b'x' | b'y' | b'z', b'p', b'2'..=b'6']);
                    if axis
                        || ["xp", "yp", "zp", "xplot", "yplot", "zplot", "autovar"]
                            .contains(&key.as_str())
                    {
                        if value.eq_ignore_ascii_case(name.as_bytes()) {
                            refs.push(f.value.clone());
                        }
                    } else if !matches!(key.as_str(), "meth" | "axes")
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
        self.check(revision)?;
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
        self.check(revision)?;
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
