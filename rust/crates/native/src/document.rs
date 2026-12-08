//! Source bytes and history belong to one locked document. A result owns its
//! byte snapshot independently of subsequent edits and of the document handle.
use crate::runtime::Reply;
use std::fmt::Write;
use xpplab_core::source::{Kind, SourceDocument};

pub fn edit(doc: &mut SourceDocument, revision: u64, args: &str) -> Result<Reply, String> {
    let tokens = args.split('\0').collect::<Vec<_>>();
    let mut extra = String::new();
    if tokens.as_slice() != ["snapshot"] && doc.revision() != revision {
        return Err("stale source revision".into());
    }
    let result = match tokens.as_slice() {
        ["snapshot"] => Ok(()),
        ["items"] => {
            extra.push_str(",\"items\":[");
            for (i, item) in doc.items().iter().enumerate() {
                if i != 0 {
                    extra.push(',');
                }
                write!(
                    extra,
                    r#"{{"kind":"{:?}","start":{},"end":{},"fields":{}}}"#,
                    item.kind,
                    item.span.start,
                    item.span.end,
                    item.fields.len()
                )
                .unwrap();
            }
            extra.push(']');
            Ok(())
        }
        ["refs", name] => {
            let refs = doc.references(name).map_err(|e| e.to_string())?;
            extra = format!(
                ",\"references\":[{}]",
                refs.into_iter()
                    .map(|r| format!("[{},{}]", r.start, r.end))
                    .collect::<Vec<_>>()
                    .join(",")
            );
            Ok(())
        }
        ["set", group, name, num] => {
            let kind = match *group {
                "parameter" => Kind::Parameter,
                "initial" => Kind::Initial,
                "setting" => Kind::Setting,
                _ => return Err("unknown scalar field".into()),
            };
            doc.set_number(
                revision,
                kind,
                name,
                num.parse().map_err(|_| "invalid value")?,
            )
        }
        ["insert", line] => doc.insert(revision, line),
        ["expression", name, expr] => doc.set_expression(revision, name, expr),
        ["rename", old, new] => doc.rename(revision, old, new),
        ["remove", name] => doc.remove(revision, name),
        ["undo"] => doc.undo(revision),
        ["redo"] => doc.redo(revision),
        _ => return Err("unknown source document operation or wrong argument count".into()),
    };
    result.map_err(|e| e.to_string())?;
    let mut reply = Reply::json(format!(
        r#"{{"backend":"rust","revision":{},"source_sha256":"{}"{extra}}}"#,
        doc.revision(),
        xpplab_core::source_fingerprint(doc.bytes())
    ));
    reply.columns = doc.bytes().to_vec();
    Ok(reply)
}
