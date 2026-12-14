import base64, json, subprocess, urllib.request, urllib.error

TOKEN = open('/home/sandbox/.vault/github-deploy-token-ahmedashour3020-c274b9/password').read().strip()
OWNER, REPO = 'NxEG', 'video-downloader'
API = 'https://api.github.com'
MSG = 'إضافة كروم MV3 + دراسة «إزاي مواقع تحميل الفيديو بتشتغل» + توثيق الاختبارات'


def call(method, path, body=None):
    data = json.dumps(body).encode() if body is not None else None
    req = urllib.request.Request(API + path, data=data, method=method)
    req.add_header('Authorization', 'Bearer ' + TOKEN)
    req.add_header('Accept', 'application/vnd.github+json')
    req.add_header('User-Agent', 'instinct-agent')
    if data:
        req.add_header('Content-Type', 'application/json')
    try:
        with urllib.request.urlopen(req, timeout=120) as r:
            return json.loads(r.read().decode() or '{}')
    except urllib.error.HTTPError as e:
        print('HTTP', e.code, method, path, e.read().decode()[:400])
        raise


files = [l[3:].strip() for l in subprocess.run(['git', 'status', '--porcelain'],
                                               capture_output=True, text=True, check=True).stdout.splitlines()]
print('files:', len(files))

head = call('GET', f'/repos/{OWNER}/{REPO}/git/ref/heads/main')['object']['sha']
base_tree = call('GET', f'/repos/{OWNER}/{REPO}/git/commits/{head}')['tree']['sha']

tree = []
for f in files:
    raw = open(f, 'rb').read()
    try:
        blob = call('POST', f'/repos/{OWNER}/{REPO}/git/blobs', {'content': raw.decode('utf-8'), 'encoding': 'utf-8'})
    except UnicodeDecodeError:
        blob = call('POST', f'/repos/{OWNER}/{REPO}/git/blobs',
                    {'content': base64.b64encode(raw).decode(), 'encoding': 'base64'})
    mode = '100755' if f.endswith('.sh') else '100644'
    tree.append({'path': f, 'mode': mode, 'type': 'blob', 'sha': blob['sha']})
    print(' blob', f, blob['sha'][:8])

t = call('POST', f'/repos/{OWNER}/{REPO}/git/trees', {'base_tree': base_tree, 'tree': tree})
c = call('POST', f'/repos/{OWNER}/{REPO}/git/commits', {'message': MSG, 'tree': t['sha'], 'parents': [head]})
call('PATCH', f'/repos/{OWNER}/{REPO}/git/refs/heads/main', {'sha': c['sha']})
print('PUSHED', c['sha'])
