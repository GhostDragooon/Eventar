rsync -a --checksum --delete --exclude node_modules --exclude .next --exclude .git --exclude '.env*' --exclude .claude --exclude graphify-out --exclude scratch-demo --exclude next-env.d.ts --exclude tsconfig.tsbuildinfo ./ $S/verify/ && cp .env.example $S/verify/.env.example
pnpm exec next build > $S/final-build.log 2>&1; echo build $?
# Re-add the temporary production launch entry
python3 ... "name": "mvp-prod", "runtimeExecutable": "bash", ... "port": 3100 ... json.loads(s); open(p,'w').write(s)
cp $S/launch.json.orig .claude/launch.json; git status --short .claude/launch.json; echo "launch.json diff lines: $(git diff .claude/launch.json | wc -l)"