"""F7: every file a run opened (traced_inputs.json from scripts/reproduce.sh) is either tracked and unmodified in git, or a private input pinned in
private_inputs.manifest.json with the same hash; and the committed traced section equals the traced set. usage: f7_check.py <run_out_dir> [--write]"""
import hashlib, json, subprocess, sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]; HERE = Path(__file__).parent; out = Path(sys.argv[1])
traced = json.loads((out / "traced_inputs.json").read_text()); private = json.loads((HERE / "private_inputs.manifest.json").read_text())
tracked = set(subprocess.run(["git", "ls-files"], cwd=ROOT, capture_output=True, text=True, check=True).stdout.splitlines())
unaccounted, changed = [], []
for rel, h in traced.items():
    if rel in private:
        if private[rel] != h: changed.append(rel)
    elif rel in tracked:
        blob = subprocess.run(["git", "hash-object", rel], cwd=ROOT, capture_output=True, text=True).stdout.strip()
        # tracked file: compare content hash with HEAD's blob content
        head = subprocess.run(["git", "show", f"HEAD:{rel}"], cwd=ROOT, capture_output=True).stdout
        if hashlib.sha256(head).hexdigest() != h: changed.append(rel)
    elif rel == f"scratch-demo/rag-store/{h}.pdf" and h in private.values():
        pass  # the store copy of a pinned corpus file (content-addressed: the name is the hash, and the same bytes are pinned in the manifest)
    else:
        unaccounted.append(rel)
section = HERE / "traced_inputs.manifest.json"
if "--write" in sys.argv: section.write_text(json.dumps(traced, sort_keys=True, indent=1) + "\n")
committed = json.loads(section.read_text()) if section.exists() else {}
diff = sorted(set(committed) ^ set(traced)) + sorted(k for k in traced if k in committed and committed[k] != traced[k])
print(json.dumps({"traced": len(traced), "private": sum(k in private for k in traced), "unaccounted_for": unaccounted, "changed_vs_pin_or_HEAD": changed, "differs_from_committed_section": diff}, indent=1))
sys.exit(1 if unaccounted or changed or diff else 0)
