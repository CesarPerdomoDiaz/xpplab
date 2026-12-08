use std::fs;
use std::path::Path;
use xpplab_core::source::{Kind, SourceDocument};

#[test]
fn original_source_partitions_are_lossless() {
    fn visit(path: &Path, count: &mut usize) {
        for entry in fs::read_dir(path).unwrap() {
            let p = entry.unwrap().path();
            if p.is_dir() {
                visit(&p, count);
                continue;
            }
            if p.extension().and_then(|v| v.to_str()) != Some("ode") {
                continue;
            }
            let bytes = fs::read(&p).unwrap();
            let document = SourceDocument::read(&bytes).unwrap();
            let mut reconstructed = Vec::new();
            for item in document.items() {
                assert_eq!(item.span.start, reconstructed.len(), "{p:?}");
                for f in &item.fields {
                    assert!(
                        item.span.start <= f.name.start
                            && f.name.end <= f.value.start
                            && f.value.end <= item.span.end
                    );
                }
                reconstructed.extend_from_slice(&document.bytes()[item.span.clone()]);
            }
            assert_eq!(reconstructed, bytes, "{p:?}");
            *count += 1;
        }
    }
    let root = Path::new(env!("CARGO_MANIFEST_DIR")).join("../../..");
    let mut count = 0;
    for dir in [
        "engine/xppaut/canonical",
        "engine/xppaut/ode",
        "engine/xppaut/tstauto",
        "examples/classics",
    ] {
        visit(&root.join(dir), &mut count);
    }
    assert!(
        count >= 218,
        "expected the historical 218-fixture corpus, got {count}"
    );
}

#[test]
fn scalar_edit_undo_and_redo_preserve_trivia_and_revisions() {
    let original=b"# source\r\npar a = 1 , rate=.5\r\nx'=rate*x+a\ninit x=2\r\n@ dt=.1, total=2\nmarkov m 2\nx'=opaque\n\xff";
    let mut d = SourceDocument::read(original).unwrap();
    assert_eq!(d.items().last().unwrap().kind, Kind::Opaque);
    d.set_number(0, Kind::Setting, "dt", 0.125).unwrap();
    let changed = d.bytes().to_vec();
    assert!(changed.windows(5).any(|s| s == b"0.125"));
    assert!(d.rename(1, "a", "alpha").is_err());
    assert!(d.set_number(0, Kind::Parameter, "a", 2.).is_err());
    d.undo(1).unwrap();
    assert_eq!(d.bytes(), original);
    d.redo(2).unwrap();
    assert_eq!(d.bytes(), changed);
    d.undo(3).unwrap();
    d.set_number(4, Kind::Initial, "x", 3.).unwrap();
    assert!(d.redo(5).is_err());
}
#[test]
fn rename_tracks_only_symbol_references_and_remove_is_atomic() {
    let original=b"# a in comment\npar a=2\npar unused=0\nx'=a*x+1.e-3\ninit x=0\n@ xp=x,yp=x\ndone\ntrailer a";
    let mut d = SourceDocument::read(original).unwrap();
    assert_eq!(d.references("a").unwrap().len(), 1);
    assert_eq!(d.references("x").unwrap().len(), 4);
    assert!(d.remove(0, "a").is_err());
    assert!(d.rename(0, "a", "x").is_err());
    assert_eq!(d.bytes(), original);
    d.rename(0, "a", "gain").unwrap();
    assert!(d.bytes().starts_with(b"# a in comment\npar gain=2"));
    assert!(d.bytes().ends_with(b"trailer a"));
    d.remove(1, "unused").unwrap();
    assert!(d.references("unused").is_err());
    d.rename(2, "x", "pos").unwrap();
    assert!(std::str::from_utf8(d.bytes())
        .unwrap()
        .contains("@ xp=pos,yp=pos"));
    assert!(d.remove(3, "pos").is_err());
}
#[test]
fn grouped_and_ambiguous_edits_do_not_commit() {
    let mut d = SourceDocument::read(b"par a=1,a=3\nx'=0\ndone\n").unwrap();
    assert!(d.set_number(0, Kind::Parameter, "a", 2.).is_err());
    assert_eq!(d.revision(), 0);
    for b in [
        &b"%[1..3]\nx'=0\n%"[..],
        b"x'=1 \\\r\nx'=0\n",
        b"#include a.ode\nx'=0\n",
    ] {
        let d = SourceDocument::read(b).unwrap();
        assert_eq!(d.items().len(), 1);
        assert_eq!(d.items()[0].kind, Kind::Opaque);
    }
}
