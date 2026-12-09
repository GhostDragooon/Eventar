cp "$R" $S/regs-client.r7.bak
python3 - <<'EOF'
...
a="""            setRoleError(null);
            setNotice('');
            setEditing(null);"""
assert s.count(a)==1
open(p,'w').write(s.replace(a,"            setEditing(null);"))
EOF
sleep_probe() { :; }; node $S/frame6.mjs before 2>&1 | tail -3; cp $S/regs-client.r7.bak "$R"; cmp "$R" $S/regs-client.r7.bak && echo "client restored"; node $S/frame6.mjs after 2>&1 | tail -3