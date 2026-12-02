"""Simple mutation-search baseline for researcher checks, never an LLM."""
import ast
import copy
import difflib
import re
import time
from safe_python import check, parse

def metrics(original, repaired):
    a = [line.rstrip() for line in original.splitlines() if line.strip()]
    b = [line.rstrip() for line in repaired.splitlines() if line.strip()]
    changed = sum((i2 - i1 + (j2 - j1) for tag, i1, i2, j1, j2 in difflib.SequenceMatcher(a=a, b=b, autojunk=False).get_opcodes() if tag != 'equal'))
    try:
        before = [type(n).__name__ for n in ast.walk(ast.parse(original))]
        after = [type(n).__name__ for n in ast.walk(ast.parse(repaired))]
        similarity = difflib.SequenceMatcher(a=before, b=after, autojunk=False).ratio()
    except SyntaxError:
        similarity = None
    return {'changed_lines': changed, 'ast_type_similarity': similarity, 'diff': '\n'.join(difflib.unified_diff(a, b, fromfile='original', tofile='repair', lineterm=''))}

def candidates(code):
    """Generate a fixed, limited mutation neighborhood; never sees a reference repair."""
    tree = parse(code)
    seen = {code}
    yield code
    names = sorted({n.id for n in ast.walk(tree) if isinstance(n, ast.Name) and isinstance(n.ctx, ast.Store)})
    for index, node in enumerate(ast.walk(tree)):
        changes = []
        if isinstance(node, ast.Assign) and len(node.targets) == 1 and isinstance(node.targets[0], ast.Name):
            changes.append(lambda n: ast.AugAssign(target=n.targets[0], op=ast.Add(), value=n.value))
        if isinstance(node, ast.Compare) and len(node.ops) == 1:
            for cls in [ast.Eq, ast.NotEq, ast.Lt, ast.LtE, ast.Gt, ast.GtE]:
                if type(node.ops[0]) != cls:
                    changes.append(lambda n, c=cls: ast.Compare(left=n.left, ops=[c()], comparators=n.comparators))
        if isinstance(node, ast.Call) and isinstance(node.func, ast.Name) and (node.func.id == 'range') and node.args:
            for op in [ast.Add, ast.Sub]:
                changes.append(lambda n, o=op: ast.Call(func=n.func, args=n.args[:-1] + [ast.BinOp(left=n.args[-1], op=o(), right=ast.Constant(1))], keywords=[]))
        if isinstance(node, ast.AugAssign) and isinstance(node.value, ast.Name):
            for name in names:
                if name != node.value.id:
                    changes.append(lambda n, s=name: ast.AugAssign(target=n.target, op=n.op, value=ast.Name(id=s, ctx=ast.Load())))
        for change in changes:
            cloned = copy.deepcopy(tree)
            target = list(ast.walk(cloned))[index]
            replacement = change(target)

            class Replace(ast.NodeTransformer):

                def generic_visit(self, n):
                    return replacement if n is target else super().generic_visit(n)
            candidate = ast.unparse(ast.fix_missing_locations(Replace().visit(cloned))) + '\n'
            if candidate not in seen:
                seen.add(candidate)
                yield candidate
    for match in re.finditer('(?m)^        return (.+)$', code):
        candidate = code[:match.start()] + '    return ' + match.group(1) + code[match.end():]
        if candidate not in seen:
            seen.add(candidate)
            yield candidate

def baseline(task):
    started = time.perf_counter()
    passing = []
    count = 0
    for code in candidates(task['buggy_code']):
        count += 1
        if check(code, task['visible_tests'])['all_passed']:
            passing.append((metrics(task['buggy_code'], code)['changed_lines'], code))
    passing.sort()
    code = passing[0][1] if passing else task['buggy_code']
    return {'repaired_code': code, 'faulty_line': None, 'explanation': 'A deterministic mutation search selected the smallest line edit passing visible examples. This is not LLM feedback.', 'candidate_count': count, 'visible_candidates_passing': len(passing), 'latency_seconds': round(time.perf_counter() - started, 6), 'source': 'mutation_baseline'}
