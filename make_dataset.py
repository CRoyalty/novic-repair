""" generate a synthetic dataset of novice-style programming tasks with single-line faults """
import json
from pathlib import Path

TASKS = []
def add(category, name, specification, code, old, new, inputs, oracle, explanation):
    assert code.count(old) == 1, (name, old)
    fixed = code.replace(old, new)
    tests = [{"args": x, "expected": oracle(*x)} for x in inputs]
    TASKS.append(dict(id=f"{category[:3]}_{len(TASKS)+1:02d}", category=category,
        title=name, specification=specification, function="solve", buggy_code=code,
        reference_code=fixed, fault_line=code[:code.index(old)].count("\n")+1,
        visible_tests=tests[:2], heldout_tests=tests[2:], explanation=explanation,
        split="development" if sum(t['category']==category for t in TASKS)==4 else "evaluation",
        provenance="AI-assisted authored synthetic novice-style task; not a student submission"))

LISTS=[[[2,4,5]], [[1,3,7]], [[]], [[0,-2,5,6]], [[8,8,8]]]
for mod in [2,3,4,5,6]:
    add('accumulator',f'Count multiples of {mod}',f'Return the number of integers divisible by {mod}. Empty lists return 0.',
        f'def solve(numbers):\n    count = 0\n    for n in numbers:\n        if n % {mod} == 0:\n            count = 1\n    return count\n',
        'count = 1','count += 1',LISTS,lambda ns,m=mod:sum(n%m==0 for n in ns),
        'Assignment resets the count. Increment the accumulator for each qualifying value.')
for cutoff in [0,5,10,15,20]:
    xs=[[[cutoff-1,cutoff,cutoff+1]],[[cutoff+4]], [[]],[[cutoff,cutoff]],[[cutoff-2,cutoff-1]]]
    add('condition',f'Count values at least {cutoff}',f'Count values greater than or equal to {cutoff}, including the boundary.',
        f'def solve(numbers):\n    count = 0\n    for n in numbers:\n        if n > {cutoff}:\n            count += 1\n    return count\n',
        f'n > {cutoff}',f'n >= {cutoff}',xs,lambda ns,c=cutoff:sum(n>=c for n in ns),
        'The strict comparison excludes values equal to the boundary. Include equality.')
for power in [1,2,3,4,5]:
    term='i' if power==1 else ' * '.join(['i']*power)
    add('boundary',f'Sum powers of integers ({power})',f'Return the sum of i to power {power} for integers 1 through n inclusive. n is between 0 and 10.',
        f'def solve(n):\n    total = 0\n    for i in range(1, n):\n        total += {term}\n    return total\n',
        'range(1, n)','range(1, n + 1)',[[3],[5],[0],[1],[7]],lambda n,p=power:sum(i**p for i in range(1,n+1)),
        'range excludes its stop value. Use n + 1 to include n.')
for multiplier in [1,2,3,4,5]:
    add('return',f'Scaled list sum ({multiplier})',f'Return {multiplier} times the sum of all list values. Empty lists return 0.',
        f'def solve(numbers):\n    total = 0\n    for n in numbers:\n        total += n * {multiplier}\n        return total\n',
        '        return total','    return total',[[[1,2,3]],[[4,5]],[[]],[[0]], [[-2,5,1]]],lambda ns,m=multiplier:sum(ns)*m,
        'The return inside the loop exits after the first value. Return after the loop finishes.')
for divisor in [2,3,4,5,6]:
    add('variable',f'Sum integer quotients ({divisor})',f'Sum n // {divisor} for every integer n in the list. Empty lists return 0.',
        f'def solve(numbers):\n    total = 0\n    for n in numbers:\n        value = n // {divisor}\n        total += n\n    return total\n',
        'total += n','total += value',[[[6,12]],[[9,3]], [[]], [[0,-6,4]],[[1,2,3,4]]],lambda ns,d=divisor:sum(n//d for n in ns),
        'The loop computes value but adds the untransformed input. Accumulate value instead.')

if __name__=='__main__':
    path=Path(__file__).parent/'data'/'tasks.json'
    path.write_text(json.dumps(TASKS,indent=2)+'\n')
    print(f'Wrote {len(TASKS)} tasks to {path.name}')
