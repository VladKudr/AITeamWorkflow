"""Export reviewed test designs to Zephyr Cloud Steps and a trace matrix."""
import csv


def require(ok, message):
    if not ok:
        raise ValueError(message)


def valid(value):
    return isinstance(value, str) and value.strip() and value.strip().upper() not in {'TODO', 'TBD', '???'}


def index(rows, fields):
    result = {}
    for row in rows:
        require(all(valid(row.get(k)) for k in fields.split()), 'Missing field: '+str(row))
        key = row['id']
        require(key not in result and len(key.split()) == 1, 'Invalid or duplicate ID: '+key)
        result[key] = row
    return result


def write(path, rows):
    with path.open('w', encoding='utf-8-sig', newline='') as f:
        csv.writer(f, quoting=csv.QUOTE_ALL).writerows(rows)
    with path.open(encoding='utf-8-sig', newline='') as f:
        require(list(csv.reader(f)) == rows, 'CSV mismatch')


def build(data):
    checks = index(data['checks'], 'id source rule')
    require(checks, 'Empty inventory')
    cases = index(data['cases'], 'id name objective pre')
    links = {k: [] for k in checks}
    rows = [['Name', 'Objective', 'Precondition', 'Step', 'Expected Result']]
    for key, case in cases.items():
        refs, steps = case['refs'], case.get('steps')
        require(isinstance(refs, list) and refs and len(set(refs)) == len(refs), key+' refs')
        require(isinstance(steps, list) and steps and len(case['name'].splitlines()) == 1, key+' steps/name')
        for ref in refs:
            require(ref in checks and not checks[ref].get('question'), key+' unknown or blocked '+str(ref))
            links[ref].append(key)
        head = [key+' '+case['name'], case['objective']+' ['+', '.join(refs)+']', case['pre']]
        for number, step in enumerate(steps, 1):
            require(isinstance(step, list) and len(step) == 3 and all(map(valid, step)), key+' invalid step')
            rows.append(head+[f'{number}. '+step[0]+'\nДанные: '+step[1], step[2]])
            head = ['', '', '']
    return rows, links


def execution(data, links):
    """Build the effective manual suite, keeping import files delta-only."""
    inventory = {t['id']: t for t in data['inventory']}
    proposals = {c['id']: c for c in data['cases']}
    header = ['ID кейса','Сценарии','Версия','Название','Предусловия','Шаг №',
              'Действие','Данные','Ожидаемый результат']
    rows, cards, details = [header], ['# Ручной прогон'], {}
    selected = {}
    for check in data['checks']:
        key = check['id']
        ids = [e['id'] for e in check['evidence']
               if e['status']=='full' and inventory[e['id']]['kind']=='manual']
        for cid in dict.fromkeys(ids + links[key]):
            selected.setdefault(cid, []).append(key)
    for cid, refs in selected.items():
        case = proposals.get(cid, inventory.get(cid))
        stage = {'new':'Новый','update':'Обновление'}.get(case.get('action'),'Действующий')
        require(valid(case.get('name')) and valid(case.get('pre')), cid+' — нужны название и предусловия')
        steps = case.get('steps')
        require(isinstance(steps,list) and steps, cid+' — отсутствуют шаги ручного кейса')
        ref = ', '.join(refs)
        lines = [cid+' · '+stage+' · '+case['name'], 'Предусловия — '+case['pre']]
        cards.extend(['','## '+lines[0],'','Сценарии — '+ref,'',lines[1]])
        for num, step in enumerate(steps,1):
            require(isinstance(step,list) and len(step)==3 and all(map(valid,step)),
                    f'{cid} — неполный шаг {num}')
            action, inputs, outcome = step
            require(action.strip().casefold()!=outcome.strip().casefold(),cid+' — результат повторяет действие')
            rows.append([cid,ref,stage,case['name'],case['pre'],str(num),*step])
            block = [f'{num}. {action}','Данные — '+inputs,'Ожидаемый результат — '+outcome]
            lines.extend(block)
            cards.extend(['',f'### Шаг {num}','','**Действие** — '+action,'',block[1],'',block[2]])
        for key in refs:
            details.setdefault(key,[]).append('\n'.join(lines))
    for check in data['checks']:
        key = check['id']
        if key not in details:
            reason = check.get('question') or 'Подтверждён только автотест. Готового ручного кейса нет.'
            details[key] = [reason]
            cards.extend(['','## '+key+' · Нет ручного кейса','',reason])
    return rows, '\n'.join(cards)+'\n', {k:'\n\n'.join(v) for k,v in details.items()}
