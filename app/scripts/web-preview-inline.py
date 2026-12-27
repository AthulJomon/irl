import sys, glob, os, base64, re
dist, out = sys.argv[1], sys.argv[2]
js = open(glob.glob(os.path.join(dist, '_expo/static/js/web/entry-*.js'))[0]).read()
paths = sorted(set(re.findall(r'"(/assets/node_modules/[^"]+)"', js)))
mime = {'.png': 'image/png', '.ttf': 'font/ttf'}
used = 0
for p in paths:
    ext = os.path.splitext(p)[1]
    if ext == '.ttf' and 'Ionicons' not in p:
        continue
    data = open(os.path.join(dist, p.lstrip('/')), 'rb').read()
    js = js.replace('"%s"' % p, '"data:%s;base64,%s"' % (mime[ext], base64.b64encode(data).decode()))
    used += 1
js = js.replace('</script', '<\\/script')
html = open(os.path.join(dist, 'index.html')).read()
html = re.sub(r'<script src="[^"]+" defer></script>', '', html)
html = html.replace('<title>irl.</title>', '<title>irl. preview</title>\n    <meta name="claude:search" content="A working preview of irl., a phone app that shows a live map of events happening in Bengaluru tonight. You browse pins on a dark city map, filter by time and category, open an event, mark yourself going, save it and drop a new event. It runs on sample events, not live data.">')
boot = "<script>try{if(location.pathname!=='/')history.replaceState(null,'','/'+location.hash)}catch(e){console.warn('irl preview: could not reset path',e)}</script>"
html = html.replace('</head>', boot + '\n  </head>')
html = html.replace('</body>', '<script>' + js + '</script>\n</body>')
html = html.replace('<!doctype html>', '<!DOCTYPE html>', 1)
open(out, 'w').write(html)
print(used, 'assets inlined;', round(len(html)/1e6, 2), 'MB')
