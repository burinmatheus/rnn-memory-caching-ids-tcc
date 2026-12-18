"""Custo de treino por experimento, a partir de custo-treino-por-execucao.csv.

Uso: python3 tcc/custo/custo.py tcc/custo/custo-treino-por-execucao.csv > tcc/custo/resultado.txt
Preços conferidos em 2026-11-19 no arquivo de preços sob demanda da AWS (publicado em 2026-11-18).
"""
import csv, collections, statistics, sys
PRICE = {'Tesla T4': 0.526, 'NVIDIA L4': 0.8048}  # US$/h, AWS us-east-1 sob demanda: g4dn.xlarge, g6.xlarge
EXP = {'cicids-reference': 1, 'cicids-embargo': 2, 'cicids-entity': 2, 'cicids-global': 2, 'cicids2018': 3,
       'rnn006': 4, 'ctu009': 5, 'probe007': 6, 'probe013': 7, 'ctu010': 8, 'ctu011': 9, 'ctu018': 10, 'probe015': 11}
def exp(d): return next(v for k, v in EXP.items() if d.startswith(k))
def role(r):
    if 'ceiling' in r['path'] or 'ablation' in r['path']: return 'aux'
    return 'mc' if r['model'].endswith('_mc') else 'base'
# a ablação por host de origem do exp. 2 é de desenvolvimento, mas sustenta o atalho de identidade no artigo
EXTRA = {'cicids-entity-source-ablation'}
rows = [r for r in csv.DictReader(open(sys.argv[1])) if r['kind'] == 'final' or r['dir'] in EXTRA]
for r in rows:
    r['e'], r['role'], r['h'] = exp(r['dir']), role(r), float(r['wall_s'] or 0) / 3600
    r['usd'] = r['h'] * PRICE.get(r['gpu'], 0)
    r['ok'] = r['state'] in ('completed', 'selected')
def S(sel): return sum(r['h'] for r in sel), sum(r['usd'] for r in sel), len(sel)
print('## Por experimento (todas as execucoes finais)')
for e in sorted({r['e'] for r in rows}):
    R = [r for r in rows if r['e'] == e]
    out = [e, sorted({r['gpu'] for r in R})]
    for ro in ('base', 'mc', 'aux'):
        X = [r for r in R if r['role'] == ro]
        if X: h, u, n = S(X); f = sum(not r['ok'] for r in X); out.append(f'{ro}: n={n} falhas={f} {h:.2f}h ${u:.2f}')
    print(*out)
gpu = [r for r in rows if r['gpu'] != 'cpu']; cpu = [r for r in rows if r['gpu'] == 'cpu']
print('GPU total %.2fh $%.2f n=%d | CPU %.2fh n=%d' % (*S(gpu), S(cpu)[0], len(cpu)))
for ro in ('base', 'mc', 'aux'):
    X = [r for r in gpu if r['role'] == ro]; print(ro, 'GPU %.2fh $%.2f n=%d' % S(X), 'falhas', sum(not r['ok'] for r in X))
print('falhas:', [(r['e'], r['path'], r['state'], r['epochs'], round(r['h'], 2)) for r in rows if not r['ok']])
# comparação MC vs base, só execuções válidas, só experimentos com par (1–8, 11) e o par 9/10, só GPU
print('\n## Par MC vs base, execucoes validas em GPU')
def pair(es_base, es_mc):
    b = [r for r in gpu if r['ok'] and r['role'] == 'base' and r['e'] in es_base]
    m = [r for r in gpu if r['ok'] and r['role'] == 'mc' and r['e'] in es_mc]
    return S(b), S(m), sum(int(r['epochs']) for r in b), sum(int(r['epochs']) for r in m)
for lab, eb, em in [('pareados 1-8,11', {1,2,3,4,5,6,7,8,11}, {1,2,3,4,5,6,7,8,11}), ('9 vs 10', {9}, {10})] + [(f'exp {e}', {e}, {e}) for e in (1,2,3,4,5,6,7,8,11)]:
    (hb, ub, nb), (hm, um, nm), epb, epm = pair(eb, em)
    print(f'{lab}: base n={nb} {hb:.2f}h ${ub:.2f} ep={epb} | mc n={nm} {hm:.2f}h ${um:.2f} ep={epm} | dif ${um-ub:+.2f} ({(um/ub-1)*100 if ub else 0:+.1f}%)')
# custo por época: mediana do tempo por época por (exp, config, L, GPU, modelo), razão MC/base na mesma GPU
print('\n## Tempo por epoca, MC/base, mesma GPU e mesma configuracao (execucoes validas)')
grp = collections.defaultdict(list)
for r in gpu:
    if r['ok'] and r['role'] in ('base', 'mc') and int(r['epochs']):
        cfg = r['path'].split('/')[-2]
        if r['e'] in (9, 10): cfg = cfg.split('-', 1)[1]  # stab011-lr… e rec018-lr… formam um par
        grp[(r['e'] if r['e'] not in (9, 10) else '9/10', cfg, r['model'].replace('_mc', ''), r['gpu'], r['role'])].append(r['h'] * 3600 / int(r['epochs']))
keys = sorted({k[:4] for k in grp}, key=str)
ratios = collections.defaultdict(list)
for k in keys:
    if (*k, 'base') in grp and (*k, 'mc') in grp:
        b, m = statistics.median(grp[(*k, 'base')]), statistics.median(grp[(*k, 'mc')])
        ratios[k[0]].append(m / b); print(k, f'base {b:.1f}s/ep mc {m:.1f}s/ep MC/base {m/b:.3f}')
    else:
        print(k, 'sem par', [x for x in ('base', 'mc') if (*k, x) in grp])
for e, v in ratios.items(): print('exp', e, 'MC/base por epoca: %.2f a %.2f' % (min(v), max(v)))
allr = [x for v in ratios.values() for x in v]; print('geral %.2f a %.2f, mediana %.2f' % (min(allr), max(allr), statistics.median(allr)))
# pares casados: mesma configuração, mesma semente, mesma GPU, as duas execuções válidas
print('\n## Pares casados (configuracao + semente + GPU, ambas validas)')
def key(r):
    cfg = r['path'].split('/')[-2]
    if r['e'] in (9, 10): cfg = cfg.split('-', 1)[1]
    return ('9/10' if r['e'] in (9, 10) else r['e'], cfg, r['model'].replace('_mc', ''), r['seed'], r['gpu'])
side = {'base': {}, 'mc': {}}
for r in gpu:
    if r['ok'] and r['role'] in side: side[r['role']][key(r)] = r
common = sorted(set(side['base']) & set(side['mc']), key=str)
tot = collections.defaultdict(lambda: [0, 0, 0, 0, 0, 0, 0])
for k in common:
    b, m = side['base'][k], side['mc'][k]
    for t in (tot[k[0]], tot['todos']):
        t[0] += 1; t[1] += b['h']; t[2] += m['h']; t[3] += b['usd']; t[4] += m['usd']; t[5] += int(b['epochs']); t[6] += int(m['epochs'])
for e, (n, hb, hm, ub, um, eb, em) in sorted(tot.items(), key=lambda t: str(t[0])):
    print(f'{e}: pares={n} base {hb:.2f}h ${ub:.2f} ep={eb} | mc {hm:.2f}h ${um:.2f} ep={em} | custo {(um/ub-1)*100:+.1f}% epocas {(em/eb-1)*100:+.1f}%')
