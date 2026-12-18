import json,sys,subprocess
S='/private/tmp/claude-501/s/388168430349/scratchpad'
t=sys.argv[1]
A,B=(f'{S}/f8/out/{t}_room{r}' for r in (1,2))
L=lambda d,f:json.load(open(f'{d}/{f}'))
ra,rb,sa,sb=L(A,'tune_results.json'),L(B,'tune_results.json'),L(A,'tune_scores.json'),L(B,'tune_scores.json')
n=len(ra);h_set=h_ord=0;full=top=0;drift=0.0;dec=0
fz=json.load(open('/Users/ivan/Eventar/scratch-demo/rag-eval-v1/live_tune.json'))['runs']
for c in ra:
    a,b=ra[c]['ranking'],rb[c]['ranking']
    if a!=b: full+=1
    if set(a[:20])!=set(b[:20]): h_set+=1
    elif a[:20]!=b[:20]: h_ord+=1
    if sa[c]['top']!=sb[c]['top']: top+=1
    sh=set(sa[c]['scores'])&set(sb[c]['scores']); drift=max([drift]+[abs(sa[c]['scores'][k]-sb[c]['scores'][k]) for k in sh])
    for r in (ra,):
        if (r[c]['status'],r[c]['reasons'])!=(fz[c]['status'],fz[c]['reasons']): dec+=1
print(t,'cases',n,'| full ranking differs',full,'| head20 set differs',h_set,'| head20 order differs',h_ord,'| api top differs',top,'| max score drift %.2e'%drift,'| room1 decisions vs frozen live_tune changed',dec)
