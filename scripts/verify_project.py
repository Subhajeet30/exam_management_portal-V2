"""Dependency-free structural checks for the EMP project."""
import ast, pathlib, re, sqlite3, sys
ROOT = pathlib.Path(__file__).resolve().parents[1]
for path in (ROOT / 'backend').rglob('*.py'):
    ast.parse(path.read_text(encoding='utf-8'), filename=str(path))
source = (ROOT / 'backend' / 'models' / 'db.py').read_text(encoding='utf-8')
match = re.search(r'SCHEMA = r"""(.*?)"""', source, re.S)
if not match:
    raise SystemExit('Could not find programmatic database schema')
conn = sqlite3.connect(':memory:')
conn.executescript(match.group(1))
tables = {r[0] for r in conn.execute("SELECT name FROM sqlite_master WHERE type='table'")}
required = {'users','courses','examinations','examiner_assignments','rubrics','slots','bookings','evaluations','evaluation_details','notifications'}
missing = required - tables
if missing:
    raise SystemExit(f'Missing tables: {sorted(missing)}')
print('Python syntax: OK')
print('SQLite schema: OK')
print('Required tables:', ', '.join(sorted(required)))
