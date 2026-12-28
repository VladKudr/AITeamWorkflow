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
        refs, steps = case['refs'], case['steps']
        require(isinstance(refs, list) and refs and len(set(refs)) == len(refs), key+' refs')
        require(isinstance(steps, list) and steps and len(case['name'].splitlines()) == 1, key+' steps/name')
        for ref in refs:
            require(ref in checks and not checks[ref].get('question'), key+' unknown or blocked '+str(ref))
            links[ref].append(key)
        head = [key+' '+case['name'], case['objective']+' ['+', '.join(refs)+']', case['pre']]
        for step in steps:
            require(isinstance(step, list) and len(step) == 3 and all(map(valid, step)), key+' invalid step')
            rows.append(head+[step[0]+'\nДанные: '+step[1], step[2]])
            head = ['', '', '']
    return rows, links
