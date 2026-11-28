"""Check the pinned Math prelude and its native saturation witnesses with egglog."""
import hashlib
import json
from pathlib import Path
import subprocess
import tempfile

FILE = Path(__file__).with_name('math-20-purified-v1.egg')
SHA = 'e3126ddcdca766738810fde52c220b799a492f3498692620126e040759eae14e'
SCHEDULE = '(run-schedule (saturate (run)))'
TABLES = 'Diff Integral Add Sub Mul Div Pow Ln Sqrt Sin Cos Const Var RipenInput'.split()


def main():
    prelude, example = FILE.read_text().split('\n;; Local input\n')
    if hashlib.sha256(prelude.encode()).hexdigest() != SHA:
        raise ValueError('versioned rules and datatype differ from the v1 contract')
    entry, tail = example.split(SCHEDULE)
    if tail.strip():
        raise ValueError('unexpected commands after saturation')
    a, b = '(RipenInput 0)', '(RipenInput 1)'
    # One native equality witness per retained source rewrite, in file order.
    rewrites = [
        (f'(Add {a} {b})', f'(Add {b} {a})'),
        (f'(Mul {a} {b})', f'(Mul {b} {a})'),
        (f'(Add {a} (Const 0))', a),
        (f'(Mul {a} (Const 0))', '(Const 0)'),
        (f'(Mul {a} (Const 1))', a),
        (f'(Sub {a} {a})', '(Const 0)'),
        (f'(Pow {a} (Const 1))', a),
        (f'(Pow {a} (Const 2))', f'(Mul {a} {a})'),
        (f'(Diff {a} (Sin {a}))', f'(Cos {a})'),
        (f'(Integral (Const 1) {a})', a),
        (f'(Integral (Cos {a}) {a})', f'(Sin {a})'),
    ]
    cases = [(f'rule-{i}', lhs, f'(check (= {lhs} {rhs}))')
             for i, (lhs, rhs) in enumerate(rewrites)]
    cases.extend([
        ('integration-by-parts', entry, ''),
        ('cyclic-entry', f'(union {a} (Mul {a} {b}))', f'(check (= {a} (Mul {b} {a})))'),
        ('already-saturated', a, ''),
        ('different-boundaries', f'(Diff {a} (Sin {b}))', ''),
    ])
    counts = '\n'.join(f'(print-size {table})' for table in TABLES)
    results = {}
    with tempfile.TemporaryDirectory() as tmp:
        source, report = Path(tmp) / 'case.egg', Path(tmp) / 'report.json'
        for name, seed, check in cases:
            source.write_text('\n'.join((prelude, seed, counts, SCHEDULE, counts, check)))
            cmd = ['egglog', '--save-report', str(report), str(source)]
            sizes = list(map(int, subprocess.check_output(cmd, timeout=15).split()))
            rounds = json.loads(report.read_text())['iterations']
            changed = [r['rule_set_report']['changed'] for r in rounds]
            n = len(TABLES)
            before, after = sum(sizes[:n]), sum(sizes[n:])
            if len(sizes) != 2*n or not 1 <= before <= 20 or not changed or changed[-1]:
                raise ValueError(f'{name}: invalid counts or missing native fixed point')
            if name == 'integration-by-parts' and (before, after) != (5, 6):
                raise ValueError('unexpected integration-by-parts closure')
            if name == 'different-boundaries' and any(changed):
                raise ValueError('distinct boundary variables incorrectly matched')
            results[name] = dict(initial=before, final=after, changed=changed)
    print(json.dumps(dict(prelude_sha256=SHA, cases=results), indent=2))


if __name__ == '__main__':
    main()
