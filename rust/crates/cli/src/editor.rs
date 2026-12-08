use super::CliResult;
use std::io::{Read, Write};
use std::path::Path;
use xpplab_core::source::{Kind, SourceDocument, MAX_BYTES};

pub(super) fn execute(path: &Path, args: &[String]) -> CliResult<bool> {
    let mut bytes = Vec::new();
    std::fs::File::open(path)
        .map_err(|e| e.to_string())?
        .take((MAX_BYTES + 1) as u64)
        .read_to_end(&mut bytes)
        .map_err(|e| e.to_string())?;
    let mut doc = SourceDocument::read(&bytes).map_err(|e| e.to_string())?;
    let args: Vec<_> = args.iter().map(String::as_str).collect();
    let mut out = std::io::stdout().lock();
    match args.as_slice() {
        ["copy"]=>{},
        ["items"]=>{
            writeln!(out,"kind,byte_start,byte_end,fields").map_err(|e|e.to_string())?;
            for i in doc.items(){writeln!(out,"{:?},{},{},{}",i.kind,i.span.start,i.span.end,i.fields.len()).map_err(|e|e.to_string())?;}
            return Ok(true)
        }
        ["refs",name]=>{
            for r in doc.references(name).map_err(|e|e.to_string())?{writeln!(out,"{},{}",r.start,r.end).map_err(|e|e.to_string())?;}
            return Ok(true)
        }
        ["set",group,name,value]=>{
            let kind=match *group {"parameter"=>Kind::Parameter,"initial"=>Kind::Initial,"setting"=>Kind::Setting,_=>return Err("expected parameter, initial or setting".into())};
            doc.set_number(0,kind,name,super::finite(value)?).map_err(|e|e.to_string())?;
        }
        ["insert",line]=>doc.insert(0,line).map_err(|e|e.to_string())?,
        ["expression",name,expr]=>doc.set_expression(0,name,expr).map_err(|e|e.to_string())?,
        ["rename",old,new]=>doc.rename(0,old,new).map_err(|e|e.to_string())?,
        ["remove",name]=>doc.remove(0,name).map_err(|e|e.to_string())?,
        _=>return Err("source MODEL copy|items|refs NAME|set parameter/initial/setting NAME VALUE|rename OLD NEW|remove NAME".into())
    }
    out.write_all(doc.bytes()).map_err(|e| e.to_string())?;
    Ok(true)
}
