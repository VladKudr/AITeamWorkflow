"""Measure existing coverage separately from proposed Zephyr designs."""
import json
import sys
import re
from pathlib import Path
from export import execution, build, index, require, valid, write


def audit(data, out):
    scope, complete = data['scope'], data['complete']
    require(valid(scope) and all(type(complete[k]) is bool for k in ('requirements','manual','auto')), 'scope')
    inv = index(data['inventory'], 'id kind level source note')
    checks = index(data['checks'], 'id source process actor initial event rule code')
    cases = index(data['cases'], 'id action')
    kinds = ('manual','auto')
    require(all(t['kind'] in kinds for t in inv.values()), 'Invalid kind')
    for t in inv.values():
        require(t['level'] in ('process','unit','component','integration','unknown'), 'Invalid level '+t['id'])
    scenarios = [['ID','Процесс','Роли','Начало','Событие','Итог','Покрытие','Действующие сквозные кейсы','Предложения','Вопрос']]
    hits = {k:set() for k in kinds}
    linked = {i:[] for i in inv}
    matrix = [['ID','Источник','Проверка','Код','Ручные','Авто','Сейчас','Доказательства','Предложения','Вопрос']]
    _, links = build(data)
    for i,c in cases.items():
        require(c.get('level')=='process' and c.get('channel') in ('ui','partner','event'), 'Expected process case '+i)
        prose = ' '.join([c['name'],c['objective'],c['pre']]+[x for step in c['steps'] for x in step])
        require(not re.search(r'контроллер|controller\b|mockmvc|mockito|\bDTO\b|\bSELECT\b.{0,150}\bFROM\b|/internal/|localhost:\d+',prose,re.I), 'Internal implementation in '+i)
        if c['channel']=='ui':
            require(not re.search(r'\b(GET|POST|PUT|PATCH|DELETE)\s+(?:https?://|/)|\bHTTP\s*[1-5]\d\d',prose,re.I), 'Internal API in UI case '+i)
        require((c['action']=='new' and i not in inv) or
                (c['action']=='update' and i in inv and inv[i]['kind']=='manual' and inv[i]['level']=='process'), 'Wrong action '+i)
    for key, check in checks.items():
        ev = index(check['evidence'],'id status proof')
        proofs, states = [], []
        for i,e in ev.items():
            status = e['status']
            require(i in inv and status in ('full','partial','stale','unknown'), 'Bad evidence '+i)
            linked[i].append(key+' '+status)
            proofs.append(i+' '+status+' '+e['proof'])
            if status=='full':
                require(inv[i]['level']=='process','Non-process evidence cannot be full: '+i)
                hits[inv[i]['kind']].add(key)
                require(i not in cases or key in cases[i]['refs'], 'Lost coverage '+i+' '+key)
        for kind in kinds:
            values = [e['status'] for i,e in ev.items() if inv[i]['kind']==kind]
            states.append(next((v for v in ('full','partial','unknown','stale') if v in values),
                               'missing' if complete[kind] else 'unknown'))
        current = next(v for v in ('full','partial','unknown','stale','missing') if v in states)
        q = check.get('question','')
        require(current=='full' or links[key] or valid(q), 'Unexplained gap '+key)
        scenarios.append([key,check['process'],check['actor'],check['initial'],check['event'],check['rule'],current,
                          ', '.join(i for i,e in ev.items() if e['status']=='full'),', '.join(links[key]),q])
        matrix.append([key,check['source'],check['rule'],check['code'],*states,current,
                       '\n'.join(proofs),', '.join(links[key]),q])
    steps, cards, details = execution(data, links)
    for sheet in (scenarios, matrix):
        sheet[0].append('Предусловия и пошаговое прохождение')
        for row in sheet[1:]:
            row.append(details[row[0]])
    table = [['ID','Тип','Уровень','Источник','Связи','Решение']]
    for i,t in inv.items():
        table.append([i,t['kind'],t['level'],t['source'],', '.join(linked[i]),t['note']])
    baseline = hits['manual'] | hits['auto']
    planned = baseline | {k for k,v in links.items() if v}
    n = len(checks)
    report = [scope,'Покрытие сквозных бизнес-сценариев по дизайну тестов. Выполнение не оценивалось.']
    for label, ids, sources in [('Ручные',hits['manual'],['manual']),('Авто',hits['auto'],['auto']),
                                ('Сейчас',baseline,kinds),('Прогноз',planned,kinds)]:
        known = complete['requirements'] and all(complete[k] for k in sources)
        report.append(label+' — '+(f'{len(ids)}/{n} ({100*len(ids)/n:.1f}%)' if known else
                                   f'подтверждено {len(ids)}, оценка неполная'))
    out.mkdir(parents=True, exist_ok=False)
    write(out/'steps.csv', steps)
    (out/'test-cases.md').write_text(cards,encoding='utf-8')
    report.append(f'Ручной прогон — {len(set(r[0] for r in steps[1:]))} кейс(ов), {len(steps)-1} шаг(ов). См. test-cases.md и steps.csv')
    write(out/'scenarios.csv',scenarios)
    write(out/'coverage.csv',matrix)
    write(out/'inventory.csv',table)
    for action,name in [('new','zephyr.csv'),('update','updates.csv')]:
        group = [c for c in cases.values() if c['action']==action]
        if group:
            write(out/name,build(dict(data,cases=group))[0])
        report.append(f'{action} — {len(group)}')
    (out/'summary.txt').write_text('\n'.join(report)+'\n',encoding='utf-8')
    print(*report,sep='\n')


if __name__=='__main__':
    audit(json.loads(Path(sys.argv[1]).read_text(encoding='utf-8-sig')),Path(sys.argv[2]))
