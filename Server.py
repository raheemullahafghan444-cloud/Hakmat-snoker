import json, os, secrets, socket, threading
from http.server import ThreadingHTTPServer, BaseHTTPRequestHandler
from urllib.parse import urlparse, parse_qs
os.chdir(os.path.dirname(os.path.abspath(__file__)))
PORT, DB, LOCK = 8000, 'db.json', threading.Lock()
db = {'menu': [{'name': 'چای', 'price': 20}, {'name': 'نوشابه', 'price': 40}], 'sessions': {}, 'orders': {}}
if os.path.exists(DB): db = json.load(open(DB, encoding='utf-8'))
def save():
    with open(DB + '.tmp', 'w', encoding='utf-8') as f: json.dump(db, f, ensure_ascii=False)
    os.replace(DB + '.tmp', DB)
def lan_ip():
    s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    try: s.connect(('10.255.255.255', 1)); return s.getsockname()[0]
    except OSError: return '127.0.0.1'
    finally: s.close()

class H(BaseHTTPRequestHandler):
    def log_message(self, *a): pass
    def send(self, body, kind='application/json', code=200):
        if kind == 'application/json': body = json.dumps(body, ensure_ascii=False)
        b = body.encode()
        self.send_response(code)
        self.send_header('Content-Type', kind + '; charset=utf-8')
        self.send_header('Content-Length', str(len(b)))
        self.send_header('Cache-Control', 'no-store')
        self.end_headers(); self.wfile.write(b)
    def local(self):
        return self.client_address[0] == '127.0.0.1' and self.headers.get('Host') in (f'localhost:{PORT}', f'127.0.0.1:{PORT}')
    def page(self, name): return open(name, encoding='utf-8').read()
    def do_GET(self):
        u = urlparse(self.path); p = u.path; q = parse_qs(u.query)
        if p == '/t': return self.send(self.page('customer.html'), 'text/html')
        if p == '/api/menu': return self.send(db['menu'])
        if p == '/api/me':
            i = q.get('id', [''])[0]
            with LOCK:
                return self.send({'session': db['sessions'].get(i), 'orders': [o for o in db['orders'].values() if o['sid'] == i]})
        if not self.local(): return self.send({'error': 'forbidden'}, code=403)
        if p == '/': return self.send(self.page('snooker_club_pro.html'), 'text/html')
        if p == '/qr': return self.send(self.page('qr.html').replace('__BASE__', f'http://{lan_ip()}:{PORT}'), 'text/html')
        if p == '/api/admin':
            with LOCK: return self.send(db)
        self.send({'error': 'not found'}, code=404)
    def do_POST(self):
        p = urlparse(self.path).path
        if self.headers.get_content_type() != 'application/json': return self.send({'error': 'bad'}, code=400)
        try:
            n = int(self.headers.get('Content-Length', 0))
            if n > 200000: raise ValueError
            x = json.loads(self.rfile.read(n))
            if p.startswith('/api/admin/') and not self.local(): return self.send({'error': 'forbidden'}, code=403)
            with LOCK:
                out = self.handle_post(p, x)
                save()
            self.send(out)
        except (ValueError, KeyError, TypeError, IndexError):
            self.send({'error': 'درخواست قبول نشد'}, code=400)
    def handle_post(self, p, x):
        S, O = db['sessions'], db['orders']
        if p == '/api/start':
            t = int(x['table']); name = str(x['name']).strip()[:40]
            if t not in range(1, 7) or not name: raise ValueError
            if any(s['table'] == t and s['status'] in ('pending', 'active') for s in S.values()):
                return {'error': 'این میز مصروف است یا درخواست دیگری دارد.'}
            i = secrets.token_urlsafe(9)
            S[i] = {'id': i, 'table': t, 'name': name, 'status': 'pending'}
            return {'id': i}
        if p == '/api/order':
            s = S[x['id']]
            if s['status'] != 'active': raise ValueError
            items = []
            for i, qty in x['items']:
                i, qty = int(i), int(qty)
                if i < 0 or not 1 <= qty <= 20: raise ValueError
                items.append({**db['menu'][i], 'qty': qty})
            if not items: raise ValueError
            k = secrets.token_urlsafe(9)
            O[k] = {'id': k, 'sid': s['id'], 'items': items, 'status': 'pending'}
        elif p == '/api/end': S[x['id']]['endAsked'] = True
        elif p == '/api/admin/session':
            S[x['id']].update(status=x['status'], invoice=x.get('invoice'))
        elif p == '/api/admin/order': O[x['id']]['status'] = x['status']
        elif p == '/api/admin/menu':
            db['menu'] = [{'name': str(m['name'])[:40], 'price': float(m['price'])} for m in x['menu']]
        else: raise ValueError
        return {'ok': True}

print(f'مدیر:  http://localhost:{PORT}\nبارکودها:  http://localhost:{PORT}/qr\nمشتریان:  http://{lan_ip()}:{PORT}/t?n=1')
ThreadingHTTPServer(('0.0.0.0', PORT), H).serve_forever()
