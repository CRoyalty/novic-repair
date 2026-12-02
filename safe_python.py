"""Bounded interpreter for a small Python subset. Never calls eval/exec/compile.

This is a prototype evaluator, not CPython or a general-purpose sandbox.
Unsupported syntax is reported separately from an incorrect answer.
"""
import ast
import copy
import operator

class Unsupported(ValueError):
    pass

class BudgetExceeded(ValueError):
    pass

class Returned(Exception):

    def __init__(self, value):
        self.value = value
BIN = {ast.Add: operator.add, ast.Sub: operator.sub, ast.Mult: operator.mul, ast.Div: operator.truediv, ast.FloorDiv: operator.floordiv, ast.Mod: operator.mod}
CMP = {ast.Eq: operator.eq, ast.NotEq: operator.ne, ast.Lt: operator.lt, ast.LtE: operator.le, ast.Gt: operator.gt, ast.GtE: operator.ge, ast.In: lambda a, b: a in b, ast.NotIn: lambda a, b: a not in b}
ALLOWED = (ast.Module, ast.FunctionDef, ast.arguments, ast.arg, ast.Return, ast.Assign, ast.AugAssign, ast.For, ast.While, ast.If, ast.Expr, ast.Pass, ast.Break, ast.Name, ast.Constant, ast.List, ast.Tuple, ast.Subscript, ast.Slice, ast.BinOp, ast.UnaryOp, ast.BoolOp, ast.Compare, ast.Call, ast.Load, ast.Store, ast.Add, ast.Sub, ast.Mult, ast.Div, ast.FloorDiv, ast.Mod, ast.USub, ast.UAdd, ast.Not, ast.And, ast.Or, ast.Eq, ast.NotEq, ast.Lt, ast.LtE, ast.Gt, ast.GtE, ast.In, ast.NotIn)

def parse(code):
    if not isinstance(code, str) or len(code) > 8000:
        raise Unsupported('Code length limit')
    tree = ast.parse(code)
    if len(tree.body) != 1 or not isinstance(tree.body[0], ast.FunctionDef):
        raise Unsupported('Provide exactly one simple Python function')
    fn = tree.body[0]
    if fn.name.startswith('_') or fn.decorator_list or fn.args.defaults or fn.args.kw_defaults or fn.args.kwonlyargs or fn.args.vararg or fn.args.kwarg:
        raise Unsupported('Only a simple function is supported')
    for node in ast.walk(tree):
        if not isinstance(node, ALLOWED):
            raise Unsupported('Unsupported syntax: ' + type(node).__name__)
        if isinstance(node, ast.Name) and node.id.startswith('_'):
            raise Unsupported('Private names disabled')
        if isinstance(node, ast.Call) and (not isinstance(node.func, ast.Name) or node.func.id not in ['len', 'range', 'sum', 'abs', 'min', 'max'] or node.keywords):
            raise Unsupported('Only len, range, sum, abs, min, max calls supported')
        if isinstance(node, ast.For) and node.orelse:
            raise Unsupported('for else is unsupported')
        if isinstance(node, ast.While) and node.orelse:
            raise Unsupported('while else is unsupported')
    return tree

class BreakLoop(Exception):
    pass

class Machine:

    def __init__(self):
        self.steps = 0

    def tick(self):
        self.steps += 1
        if self.steps > 10000:
            raise BudgetExceeded('Step budget exceeded')

    def bound(self, v):
        if isinstance(v, (int, float)) and (abs(v) > 10 ** 9 or v != v):
            raise BudgetExceeded('Numeric bound exceeded')
        if isinstance(v, (list, tuple, str, range)) and len(v) > 1000:
            raise BudgetExceeded('Collection bound exceeded')
        return v

    def value(self, n, e):
        self.tick()
        if isinstance(n, ast.Constant):
            return self.bound(n.value)
        if isinstance(n, ast.Name):
            return e[n.id]
        if isinstance(n, (ast.List, ast.Tuple)):
            return self.bound([self.value(x, e) for x in n.elts])
        if isinstance(n, ast.BinOp):
            a, b = (self.value(n.left, e), self.value(n.right, e))
            if isinstance(n.op, ast.Mult) and isinstance(a, (list, str)) and isinstance(b, int) and (len(a) * max(b, 0) > 1000):
                raise BudgetExceeded('Collection bound exceeded')
            if isinstance(n.op, ast.Mult) and isinstance(b, (list, str)) and isinstance(a, int) and (len(b) * max(a, 0) > 1000):
                raise BudgetExceeded('Collection bound exceeded')
            return self.bound(BIN[type(n.op)](a, b))
        if isinstance(n, ast.UnaryOp):
            x = self.value(n.operand, e)
            return self.bound(-x if isinstance(n.op, ast.USub) else +x if isinstance(n.op, ast.UAdd) else not x)
        if isinstance(n, ast.BoolOp):
            for part in n.values:
                x = self.value(part, e)
                if isinstance(n.op, ast.And) and (not x):
                    return x
                if isinstance(n.op, ast.Or) and x:
                    return x
            return x
        if isinstance(n, ast.Compare):
            left = self.value(n.left, e)
            for op, rightnode in zip(n.ops, n.comparators):
                right = self.value(rightnode, e)
                if not CMP[type(op)](left, right):
                    return False
                left = right
            return True
        if isinstance(n, ast.Subscript):
            return self.value(n.value, e)[self.value(n.slice, e)]
        if isinstance(n, ast.Slice):
            return slice(*(self.value(x, e) if x else None for x in [n.lower, n.upper, n.step]))
        if isinstance(n, ast.Call):
            args = [self.value(a, e) for a in n.args]
            fun = {'len': len, 'range': range, 'sum': sum, 'abs': abs, 'min': min, 'max': max}[n.func.id]
            return self.bound(fun(*args))
        raise Unsupported(type(n).__name__)

    def target(self, n, v, e):
        if not isinstance(n, ast.Name):
            raise Unsupported('Only named assignment targets supported')
        e[n.id] = self.bound(v)

    def block(self, nodes, e):
        for n in nodes:
            self.tick()
            if isinstance(n, ast.Return):
                raise Returned(self.value(n.value, e) if n.value else None)
            elif isinstance(n, ast.Assign):
                v = self.value(n.value, e)
                for t in n.targets:
                    self.target(t, v, e)
            elif isinstance(n, ast.AugAssign):
                self.target(n.target, BIN[type(n.op)](self.value(n.target, e), self.value(n.value, e)), e)
            elif isinstance(n, ast.If):
                self.block(n.body if self.value(n.test, e) else n.orelse, e)
            elif isinstance(n, ast.For):
                for item in self.value(n.iter, e):
                    self.tick()
                    self.target(n.target, item, e)
                    try:
                        self.block(n.body, e)
                    except BreakLoop:
                        break
            elif isinstance(n, ast.While):
                while self.value(n.test, e):
                    self.tick()
                    try:
                        self.block(n.body, e)
                    except BreakLoop:
                        break
            elif isinstance(n, ast.Expr):
                self.value(n.value, e)
            elif isinstance(n, ast.Break):
                raise BreakLoop()
            elif not isinstance(n, ast.Pass):
                raise Unsupported(type(n).__name__)

def run(code, args):
    fn = parse(code).body[0]
    params = fn.args.posonlyargs + fn.args.args
    if len(params) != len(args):
        raise Unsupported('Argument count mismatch')
    m = Machine()
    e = {p.arg: copy.deepcopy(m.bound(a)) for p, a in zip(params, args)}
    try:
        m.block(fn.body, e)
    except Returned as r:
        return r.value
    return None

def check(code, tests):
    rows = []
    for t in tests:
        try:
            got = run(code, t['args'])
            expected = t['expected']
            ok = type(got) == type(expected) and got == expected
            rows.append(dict(passed=ok, actual=got, expected=expected, args=t['args']))
        except (Exception, RecursionError) as exc:
            rows.append(dict(passed=False, error=type(exc).__name__ + ': ' + str(exc), expected=t['expected'], args=t['args']))
    return dict(passed=sum((r['passed'] for r in rows)), total=len(rows), all_passed=all((r['passed'] for r in rows)), tests=rows)
