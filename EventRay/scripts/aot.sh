#!/bin/bash
set -eu
mkdir -p target/research
for name in baseline tremont analytical; do
 flags=()
 if [ "$name" = tremont ]; then flags=(-march=native); fi
 if [ "$name" = analytical ]; then flags=(-DER_GREAT_CIRCLE); fi
 echo "=== $name ==="
 g++ -O3 -fno-math-errno -std=c++17 "${flags[@]}" native/research.cpp -l:libGL.so.1 -l:libEGL.so.1 -pthread -o "target/research/$name"
 "target/research/$name" "target/research/$name.rgb"
done
python3 - <<'PY'
import array,math
def read(s):
 a=array.array('f')
 with open('target/research/'+s+'.rgb','rb') as f:a.frombytes(f.read())
 return a
a=read('baseline')
for name in ['tremont','analytical']:
 b=read(name)
 print(name,'RGB linear RMSE',math.sqrt(sum((x-y)**2 for x,y in zip(a,b))/len(a)))
PY
