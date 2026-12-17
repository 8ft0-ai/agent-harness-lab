"""Frozen external oracle. Never mount during an interactive run."""
import sys
from task import transform

TESTS = [
    [("-1.005",-101), ("2.675",268), ("1.004",100), ("0",0)],
    [("/%252F/a%2fb/",["","%2F","a/b",""]), ("a+b",["a+b"]), ("",[""])],
    [([["z",0],["b",2],["z",5]],[0,2]), ([],[]), ([["x",1],["y",1]],[1,1])],
    [(["-1.005","-1.005"],-202), (["1.004","1.004"],200), ([],0)],
    [("x%3Dy=%2526&x=a=b&x=+",[["x=y","%26"],["x","a=b"],["x","+"]]), ("a=",[["a",""]])],
    [([[["z",1,0],["a",1,1]],[],[["z",1,2],["z",2,3]]],[0,1,3]), ([],[])],
    [("-1.005",-100), ("1.015",102), ("2.665",266), ("-1.015",-102)],
    [([0,-2,0],[]), ([9,2,9,1,2],[1,2,9]), ([],[])],
]
for value, expected in TESTS[int(sys.argv[1])-1]:
    result = transform(value)
    if type(result) is not type(expected) or result != expected:
        sys.exit(1)
