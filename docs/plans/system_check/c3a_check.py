"""C3a: read c3a_grid output (stdin), check each cell. Expected results come from three independent sources that must agree
(real statement SQLSTATE, has_table_privilege, ACL) plus the doctrine below. Prints a summary and exits 1 on any mismatch."""
import collections, json, sys
cells = [l.rstrip("\n").split("|") for l in sys.stdin if l.count("|") == 5]
bad = []
for role, tbl, op, st, has, acl in cells:
    allowed = st != "42501-grant"
    if not (allowed == (has == "true")): bad.append((role, tbl, op, "statement vs has_table_privilege", st, has))
    if has != acl: bad.append((role, tbl, op, "has_table_privilege vs ACL", has, acl))
# doctrine (CLAUDE.md Hard rule 11): audited tables are not writable by any application role; lifecycle table keeps service_role DELETE
NO_WRITE = {"public.credit_ledger", "public.audit_events", "public.event_application_snapshots", "public.practitioner_licences"}
EXPECT = {(r, t, o): "42501-grant" for t in NO_WRITE for r in ("anon", "authenticated", "service_role") for o in ("INSERT", "UPDATE", "DELETE")}
for r in ("anon", "authenticated"): EXPECT[(r, "public.practitioner_licences", "DELETE")] = "42501-grant"
del EXPECT[("service_role", "public.practitioner_licences", "DELETE")]
got = {(r, t, o): st for r, t, o, st, *_ in cells}
for k, v in EXPECT.items():
    if got.get(k) != v: bad.append((*k, "doctrine expects 42501 permission denied", got.get(k), ""))
if got.get(("service_role", "public.practitioner_licences", "DELETE")) == "42501-grant": bad.append(("service_role", "public.practitioner_licences", "DELETE", "lifecycle table must keep service_role DELETE", "42501", ""))
tables = sorted({c[1] for c in cells})
anon_w = sorted({(t, o) for r, t, o, st, *_ in cells if r == "anon" and o != "SELECT" and st != "42501-grant"})
print(json.dumps({"tables": len(tables), "cells": len(cells), "mismatches": len(bad), "anon_write_cells": anon_w, "states": dict(collections.Counter(c[3] for c in cells))}, indent=1))
for b in bad: print("MISMATCH", b)
sys.exit(1 if bad or len(cells) != 12 * len(tables) else 0)
