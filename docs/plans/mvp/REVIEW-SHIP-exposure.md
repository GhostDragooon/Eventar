# REVIEW-SHIP: public-exposure lens (pre-push, public repo)

Date: 2026-12-01. Scope: commit-candidates list plus `git diff origin/main..main`. Read-only. No secret values or personal data are quoted here.

## Verdict
No BLOCKER found by this lens. No secret and no private person's data found by the pattern scans. Two MAJOR items need the owner's answer before the push.

## MAJOR

### M1. The push newly publishes a list of open weaknesses
All lines below are new against origin/main unless marked.
- docs/DEFERRED.md:131 (direct Auth endpoint call skips the app limit), :142 (remaining lock-out path), :144 (limiter key hashing), :137 (anon-readable columns), :140 (unchecked URL field), :164 (no storage object cap), :145 (body read before size cap), :133 (limiter fail mode).
- docs/plans/mvp/REVIEW-BATCH-dev-server.md:12, :24, :30 (attack scenarios with file:line). Finding 1 is partly fixed since (see the DEFERRED lock-out row).
- docs/plans/security-audit-20261104.md, section "Status 2026-11-25" (open and deferred rows; says the 20261125 migrations are not on the hosted database). The older findings, including H1 and M2 detail, are already public in origin/main.
- docs/plans/handoff_20261130-mvp-ready.md:28 and the four supabase/migrations/20261125*.sql files show which fixes the hosted database lacks. docs/plans/handoff_20261130-b9-s2a-f1a.md:23 (unpushed commit) names a direct-write gap.
- Exposure limits: the hosted project reference is already public in origin/main (28 files). No hosted-style JWT (eyJhbGciOi) with a decodable payload and no sb_ key was found in any git history. Evidence file docs/security/evidence/2026-11-25-baseline-status.md says no public production hostname exists (document claim, not checked).
- Owner choice: (a) publish as is; (b) apply the 20261125 migrations to the hosted database first (needs go); (c) hold REVIEW-BATCH-*, the audit status section and the open DEFERRED rows out of the public repo. Recommend (b) or (c) if the hosted database holds real data. The audit-related DEFERRED rows are not in the two unpushed commits, so they can be held back at commit time.

### M2. Business planning document, new
- docs/crm/2026-11-30-crm-omnichannel-exploration.md (411 lines): product strategy, block plan, channel and vendor choices, entry gates, pricing left open. No names, prices, or personal data seen (headings, sections 1-3 and 9-13, and a term grep; not read in full). .graphifyignore now excludes docs/crm/, and graph output does not mention it. Ask the owner. Default: exclude.

## MINOR
- m1. 10 autoharness session and lock files in five folders are untracked and not ignored: .claude/skills/.claude/, .claude/skills/eventar-mvp-acceptance-walk/.claude/, "app/events/[id]/details/.claude/", docs/plans/.claude/, supabase/migrations/.claude/. Content is 0 or 1 byte plus a session id in the name. Exclude. Cause: .gitignore anchors /.claude/autoharness/ to the root. Use **/.claude/autoharness/. 25 similar files are already tracked in origin/main (removal is a separate choice).
- m2. 9 claude.ai artifact links are new (e.g. docs/plans/mvp/GATES-mvp-ready.md:103,125,190,271; REVIEW-FINAL-summary-r5.md:46), 2 already public; graph.json holds one in source_url. Private by default; if any artifact was shared by link, it becomes reachable. Ask the owner to confirm none is shared.
- m3. Machine-local paths (/Users/<name>) in graph output, skills, plans, CLAUDE.md. Same kind is already public. Accept.
- m4. graphify-out: graph.json 9.5 MB, 196 new cache files (about 1 MB set with stat-index), 1807 cache files already tracked. stat-index.json lists names and hashes (not content) of two ignored files: .claude/settings.local.json and supabase/.temp/linked-project.json. All 1760 graph sources exist in the repo tree; none is outside it or ignored. Commit per current convention.
- m5. .claude/skills/eventar-db-state-review/SKILL.md and graph.json contain the hosted project reference. Already public.

## Not findings (checked)
- Database connection strings (13 file:line hits): all 127.0.0.1:54322 with the local default password.
- tests/helpers/clients.ts:53 test password fixture; app/invite/[token]/page.test.tsx:32,92 test token constant (inferred fixture from test context); .env.example:2,3 short placeholders.
- 4 key-pattern hits in graphify-out/graph.json: substrings inside lower-case identifiers.
- Long hex hits: workflow action commit pins, graph cache content hashes, one hash in a skill evidence file.
- Emails: only test, example or placeholder domains; app/account/actions.ts:282 is a placeholder in a comment. Commit authors in the two unpushed commits use a .local address.
- .github/workflows: no pull_request_target; the new ledger job uses only the runner-local stack.

## Path groups
| Path group | Action | Reason |
|---|---|---|
| app/, components/, lib/, tests/, scripts/, root config, vitest, package.json | commit | no exposure hit |
| .env.example, .github/ (workflows, dependabot), .graphifyignore, CLAUDE.md | commit | placeholders only |
| supabase/migrations/*.sql, supabase/seed.sql | commit | code; see M1 on timing against the hosted database |
| docs/DEFERRED.md, docs/plans/security-audit-20261104.md, docs/security/, docs/plans/mvp/REVIEW-BATCH-*, 2026-11-30 handoffs | ask | M1 |
| other docs/ (plans, GATES, REVIEW-FINAL, runbook, architecture, db, ops) | commit | no secret or personal data; runbook describes planned edge setup only |
| docs/crm/ | ask (default exclude) | M2 |
| .claude/skills/ SKILL.md, references, ledgers, scripts, templates | commit | no exposure hit |
| every nested .claude/autoharness/ file (10) | exclude | m1 |
| graphify-out/ (graph, report, manifest, labels, cache) | commit | m4 |
| two unpushed commits (28 files) | push | patch scan: no key, token, hosted host; see M1 for the handoff line |

## Scan method
Set: candidate list plus `git diff --name-only origin/main..main`, existing files only: 637. Command shape: `xargs -0 /usr/bin/grep -IHnoE -e <pattern>` (working-tree content). Patterns:
```
scan jwt 'eyJ[A-Za-z0-9_-]{15,}\.[A-Za-z0-9_-]{10,}\.[A-Za-z0-9_-]{10,}'
scan jwtfrag 'eyJhbGciOi[A-Za-z0-9_-]{5,}'
scan keys '(sb_(secret|publishable)_[A-Za-z0-9_-]{15,}|sbp_[a-f0-9]{30,}|re_[A-Za-z0-9]{8,}_[A-Za-z0-9]{10,}|sk-(ant-|proj-)?[A-Za-z0-9_-]{24,}|sk_(live|test)_[A-Za-z0-9]{16,}|gh[pousr]_[A-Za-z0-9]{30,}|github_pat_[A-Za-z0-9_]{30,}|AKIA[0-9A-Z]{16}|AIza[0-9A-Za-z_-]{35}|xox[baprs]-[0-9A-Za-z-]{10,}|whsec_[A-Za-z0-9+/=]{20,}|vercel_[A-Za-z0-9]{20,}|0x4AAAAAA[A-Za-z0-9_-]{10,})'
scan pem '-----BEGIN [A-Z ]*PRIVATE KEY-----'
scan connstr '(postgres(ql)?|mysql|redis|mongodb(\+srv)?|amqp|smtps?)://[^:/@[:space:]"'"'"']+:[^@[:space:]"'"'"']+@[^[:space:]"'"'"'/]+'
scan assign '(SECRET|TOKEN|PASSWORD|PASSWD|API_KEY|SERVICE_ROLE_KEY|ANON_KEY|PRIVATE_KEY|PEPPER|SALT)[A-Z_]*[[:space:]]*[=:][[:space:]]*["'"'"']?[A-Za-z0-9+/_.=-]{16,}'
scan magic '(token_hash=|access_token=|refresh_token=|[?&#]token=|[?&]code=|/invite/|/auth/(callback|confirm)\?)[A-Za-z0-9_.-]{12,}'
scan hex '(^|[^A-Fa-f0-9/_-])[a-f0-9]{40,64}($|[^A-Fa-f0-9])'
scan email '[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}'
scan hosted '([a-z]{20}\.supabase\.(co|com|in)|project[-_ ]?ref[^a-z0-9]{1,6}[a-z]{20}|prj_[A-Za-z0-9]{20,}|team_[A-Za-z0-9]{20,}|pooler\.supabase\.com)'
scan phone '(\+852[ -]?[0-9]{4}[ -]?[0-9]{4}|\+[0-9]{1,3}[ -][0-9]{3,4}[ -][0-9]{3,4}([ -][0-9]{3,4})?)'
scan hkid '(^|[^A-Za-z0-9])[A-Z]{1,2}[0-9]{6}\([0-9A]\)'
scan localpath '/Users/[a-z]+'
```
Also: case-insensitive grep for password/secret literals, PGPASSWORD, Bearer; `git log -p origin/main..main` grep for JWT, sb_secret_, sbp_, private key, sk-, gh token, supabase.co host, and emails; `git log --all -p -S'eyJhbGciOi'`; `git log --all -G'sb_(publishable|secret)_...'`; exact-value search for the local linked project ref and org id against the set and origin/main (values not printed); `git check-ignore --no-index`; graph.json source_file, author, source_url checks.

## Not scanned
- Content already in origin/main, except where compared above. Older history only for the two key patterns.
- No entropy scanner (gitleaks, trufflehog) was run; a secret with an unlisted shape could pass.
- Names of private individuals: no name detection beyond email, phone and ID patterns. Evidence files, ledgers and most docs were not read line by line.
- Ignored files and .env* files other than .env.example.
- docs/plans/mvp/REVIEW-SHIP-*.md (written during this review, not in the candidate list). Scan them before commit; decide with M1 whether to publish them.
- No binary files or screenshots are in the set.
