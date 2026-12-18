"""Extrai, de results/<dir>/**/run.json e history.jsonl, o tempo de treino de cada execução.

Uso (na raiz do repositório): python3 tcc/custo/extrair_tempos.py <dir> ... > tcc/custo/custo-treino-por-execucao.csv
wall_s vai do início da execução (run.json timestamp_ms) ao fim da última época (history.jsonl);
sci_s é a soma do tempo de treino e de validação registrado em cada época.
"""
import json, glob, os, sys, csv
dirs = sys.argv[1:]
w = csv.writer(sys.stdout)
w.writerow(['dir','path','run_id','model','seed','L','kind','state','device','gpu','epochs','start_ms','last_ms','wall_s','sci_s','created','updated','parent'])
for d in dirs:
    for rj in sorted(glob.glob(f'results/{d}/**/run.json', recursive=True)):
        try: r = json.load(open(rj))
        except Exception as e: continue
        rd = os.path.dirname(rj)
        env = r.get('environment') or {}
        if not isinstance(env, dict) or 'device' not in env:
            try: env = json.load(open(os.path.join(rd,'environment.json')))
            except Exception: env = {}
        gpu = env.get('accelerator') or ('cpu' if env.get('device')=='cpu' else '')
        if not gpu:
            for k,v in env.items():
                if 'gpu' in k.lower() or 'cuda_device' in k.lower(): gpu = f'{k}={v}'
        hp = os.path.join(rd,'history.jsonl')
        ep=0; last=None; sci=0.0
        if os.path.exists(hp):
            for l in open(hp):
                try: e=json.loads(l)
                except: continue
                ep+=1; last=e.get('timestamp_ms')
                for part in ('train','validation'):
                    sci += (e.get(part) or {}).get('scientific_seconds') or 0
        ec = r.get('effective_configuration',{})
        start = r.get('timestamp_ms')
        w.writerow([d, os.path.relpath(rd,'results'), r.get('run_id'), r.get('model') if isinstance(r.get('model'),str) else ec.get('model_name'), r.get('seed'),
            (ec.get('sequence') or {}).get('length'), r.get('experiment_kind') or ec.get('experiment_kind'), r.get('state'),
            env.get('device'), gpu, ep, start, last, (last-start)/1000 if (last and start) else '', round(sci,1), r.get('created_at'), r.get('updated_at'), r.get('parent_run_id')])
