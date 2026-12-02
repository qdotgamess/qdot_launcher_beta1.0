import py_compile, pathlib, sys
files = sorted(pathlib.Path('.').glob('qdot_*.py'))
for f in files:
    py_compile.compile(str(f), doraise=True)
    print(f'[OK] {f.name}')
print(f'Verified {len(files)} core modules with zero syntax errors.')
