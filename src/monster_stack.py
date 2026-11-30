#!/usr/bin/env python3
"""Recover call arguments by backward stack slicing within a basic block.
Unknown values retain their positions; no assumptions about incoming registers.
"""
import argparse
import csv
from pathlib import Path
from monster_stats import FIELDS


def recover(ins, targets, index, count):
    stack = []
    # Build a straight-line suffix with no incoming edges into its interior.
    start = index
    while start > 0 and ins[start][0] not in targets:
        if ins[start-1][1] in ('jump', 'jump_if_zero', 'pop_ret_or_pos', 'push_ret_or_pos') and not (ins[start-1][1] in ('pop_ret_or_pos','push_ret_or_pos') and ins[start-1][2] == 0):
            break
        start -= 1
    regs = {}
    ret = None
    def pop():
        return stack.pop() if stack else None
    for _, op, arg in ins[start:index]:
        if op == 'push': stack.append(arg)
        elif op == 'push_var': stack.append(regs.get(arg))
        elif op in ('push_bp_neg','push_bp_pos'): stack.append(None)
        elif op == 'push_ret_or_pos' and arg == 0: stack.append(ret)
        elif op == 'set_ret': ret = arg
        elif op == 'pop_var': regs[arg] = pop()
        elif op == 'pop_ret_or_pos' and arg == 0: ret = pop()
        elif op in ('pop_bp_neg','pop_bp_pos'): pop()
        elif op == 'call_engine': ret = None
        elif op in ('add_sp','sub_sp'):
            delta = arg if op == 'add_sp' else -arg
            if abs(delta) > 128: stack.clear()
            elif delta >= 0:
                for _ in range(delta): pop()
            else: stack.extend([None] * -delta)
        elif op == 'unary':
            a = pop()
            stack.append(signed({0: lambda: int(not a), 1: lambda: -a, 2: lambda: ~a}[arg]()) if a is not None and arg in (0,1,2) else None)
        elif op == 'binary':
            a,b = pop(),pop()
            stack.append(binary(arg,a,b))
        else:
            stack.clear(); regs.clear(); ret = None
    return (list(reversed(stack)) + [None]*count)[:count]


def signed(v): return ((v+32768)&65535)-32768


def binary(op,a,b):
    if a is None or b is None: return None
    if op in (12,13) and not 0 <= a < 16: return None
    def div(): return (abs(b)//abs(a)) * (-1 if (a<0)!=(b<0) else 1)
    ops = [lambda: bool(b and a),lambda: bool(b or a),lambda: a==b,lambda: a!=b,lambda: a>b,lambda: a>=b,lambda: a<b,lambda: a<=b,lambda: a+b,lambda: b-a,lambda: a*b,div,lambda: b>>a,lambda: b<<a,lambda: a&b,lambda: a|b,lambda: b-div()*a,lambda: a^b]
    try: return signed(int(ops[op]())) if 0<=op<len(ops) else None
    except ZeroDivisionError: return None


def main():
    p=argparse.ArgumentParser(description=__doc__); p.add_argument('input',type=Path); p.add_argument('output',type=Path); a=p.parse_args()
    with a.input.open() as f,a.output.open('w',newline='') as o:
        w=csv.writer(o,delimiter='\t',lineterminator='\n'); w.writerow(['source','pc','recovered','status']+FIELDS)
        source=''; ins=[]; targets=set(); calls=[]
        def flush():
            indices={x[0]:i for i,x in enumerate(ins)}
            for pc,old in calls:
                vals=recover(ins,targets,indices[pc],42)
                for i,v in enumerate(old):
                    if vals[i] is not None and vals[i]!=v: raise ValueError(f'conflict {source}:{pc}:{i}')
                    vals[i]=v
                n=sum(v is not None for v in vals)
                w.writerow([source,pc,n,'complete' if n==42 else 'partial',*vals])
        for line in f:
            if line.startswith('# '):
                flush(); source='/'.join(Path(line[2:].strip()).parts[-2:]); ins=[]; targets=set(); calls=[]; continue
            r=line.rstrip('\n').split('\t')
            if r[0]=='ins':
                pc,op,arg=int(r[1]),r[2],int(r[3]); ins.append((pc,op,arg))
                if op in ('jump','jump_if_zero'): targets.add(arg&32767)
            elif r[0]=='entry' and int(r[2])!=65535: targets.update((int(r[2]),int(r[2])+1))
            elif r[0]=='monster-property': calls.append((int(r[1]),list(map(int,r[3:]))))
        flush()

if __name__=='__main__': main()
