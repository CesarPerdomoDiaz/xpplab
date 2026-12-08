//! A bounded subset of form_ode.c's textual index expansion. A range declares
//! one row per integer, in order. Only literal subscripts and j, j+n, j-n are supported.
use crate::Error;

fn integer(s: &str) -> Result<i32, Error> {
    if s.is_empty() || !s.bytes().all(|c| c.is_ascii_digit()) {
        return Err(Error::new("unsupported array index"));
    }
    s.parse::<i32>()
        .ok()
        .filter(|v| *v <= 9999)
        .ok_or_else(|| Error::new("array index exceeds native limit"))
}

pub(crate) fn expand(
    line: &str,
    mut emit: impl FnMut(&str) -> Result<(), Error>,
) -> Result<(), Error> {
    if !line.contains('[') {
        return emit(line);
    }
    let mut range = None;
    let mut rest = line;
    while let Some((_, tail)) = rest.split_once('[') {
        let (sub, after) = tail
            .split_once(']')
            .ok_or_else(|| Error::new("unclosed array subscript"))?;
        if let Some((lo, hi)) = sub.split_once("..") {
            if range.is_some()
                || line
                    .split_once('=')
                    .is_none_or(|(left, _)| !left.contains(".."))
            {
                return Err(Error::new(
                    "only one declaration range is supported per statement",
                ));
            }
            let (lo, hi) = (integer(lo)?, integer(hi)?);
            if lo > hi || hi - lo >= 1024 {
                return Err(Error::new("unsupported array range or expansion limit"));
            }
            range = Some((lo, hi));
        }
        rest = after;
    }
    let (lo, hi) = range.unwrap_or((0, 0));
    for j in lo..=hi {
        let mut row = String::new();
        rest = line;
        while let Some((prefix, tail)) = rest.split_once('[') {
            let (sub, after) = tail.split_once(']').unwrap();
            row.push_str(prefix);
            let value = if sub.contains("..") {
                j
            } else if let Some(offset) = sub.strip_prefix('j') {
                if range.is_none() {
                    return Err(Error::new("array j requires a declaration range"));
                }
                match offset.as_bytes().first() {
                    None => j,
                    Some(b'+') => j + integer(&offset[1..])?,
                    Some(b'-') => j - integer(&offset[1..])?,
                    _ => return Err(Error::new("unsupported array index expression")),
                }
            } else {
                integer(sub)?
            };
            if value < 0 {
                return Err(Error::new("negative array subscript is unsupported"));
            }
            row.push_str(&value.to_string());
            rest = after;
        }
        row.push_str(rest);
        emit(&row)?;
    }
    Ok(())
}
