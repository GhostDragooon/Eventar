cd /Users/ivan/Eventar && git status --porcelain | wc -l  →  564
# A peer session is editing the shared tree, so gate HEAD plus this session's TypeScript change only.
git -C "$SRC" archive HEAD | tar -x -C "$C"
cp "$SRC/tests/rls/rag_audited_table_writes.rls.test.ts" "$C/tests/rls/"