"""Extract every inline <script> from the WebGL build and syntax-check it.

The page has no build step, so a broken edit only shows up as a runtime error in the
browser - and only if the branch that contains it happens to run. node --check parses
the whole file without running it, which is the cheap version of "did I close that brace".
"""
import pathlib
import re
import subprocess
import sys
import tempfile

SRC = pathlib.Path(__file__).resolve().parent / 'spider3d_webgl.html'
html = SRC.read_text(encoding='utf-8', errors='replace')

# <script ...> ... </script>; the world-data block is JSON, not JS.
blocks = []
for m in re.finditer(r'<script([^>]*)>(.*?)</script>', html, re.S | re.I):
    attrs, body = m.group(1), m.group(2)
    if 'application/json' in attrs:
        continue
    if 'src=' in attrs:
        continue
    line = html[:m.start()].count('\n') + 1
    blocks.append((line, body))

print('inline script blocks: %d' % len(blocks))
bad = 0
for i, (line, body) in enumerate(blocks):
    with tempfile.NamedTemporaryFile('w', suffix='.js', delete=False, encoding='utf-8') as f:
        f.write(body)
        path = f.name
    r = subprocess.run(['node', '--check', path], capture_output=True, text=True)
    if r.returncode != 0:
        bad += 1
        print('BLOCK %d (starts at html line %d) FAILED' % (i, line))
        print(r.stderr.strip()[:1200])
    else:
        print('BLOCK %d (html line %d, %d chars) ok' % (i, line, len(body)))
print('RESULT: %d/%d blocks parse' % (len(blocks) - bad, len(blocks)))
sys.exit(1 if bad else 0)
