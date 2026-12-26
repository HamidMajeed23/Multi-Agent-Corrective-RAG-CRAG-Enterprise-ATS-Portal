import requests, sys, time
BASE='http://127.0.0.1:8002'
results={}

def check(name, func):
    try:
        ok, info = func()
        results[name] = (ok, info)
    except Exception as e:
        results[name] = (False, str(e))

# 1. OpenAPI
check('openapi', lambda: (requests.get(f'{BASE}/openapi.json', timeout=5).status_code==200, 'openapi.json'))
# 2. List documents
r=requests.get(f'{BASE}/api/v1/documents', timeout=5)
check('list_documents', lambda: (r.status_code==200, f'status {r.status_code}'))
ids = []
if r.status_code==200:
    try:
        body=r.json()
        ids=[d['id'] for d in body.get('documents',[])]
    except Exception:
        pass

# 3. Upload (v1)
try:
    p='C:/Users/hp/Desktop/RAG/uploaded_documents/023dd873-7852-4ca4-a512-e624f27d31a2_sample_test.txt'
    with open(p,'rb') as f:
        r2 = requests.post(f'{BASE}/api/v1/documents/upload', files={'file':('sample.txt',f)}, timeout=20)
    check('upload_v1', lambda: (r2.status_code==201, f'status {r2.status_code}'))
    if r2.status_code==201:
        ids.append(r2.json().get('id'))
except Exception as e:
    results['upload_v1']=(False,str(e))

# 4. Upload compatibility (/api)
try:
    p='C:/Users/hp/Desktop/RAG/uploaded_documents/023dd873-7852-4ca4-a512-e624f27d31a2_sample_test.txt'
    with open(p,'rb') as f:
        r3 = requests.post(f'{BASE}/api/documents/upload', files={'file':('sample.txt',f)}, timeout=20)
    check('upload_api_compat', lambda: (r3.status_code in (200,201), f'status {r3.status_code}'))
    if r3.status_code in (200,201):
        ids.append(r3.json().get('id'))
except Exception as e:
    results['upload_api_compat']=(False,str(e))

# 5. Get document and chunks for first id
if ids:
    doc_id=ids[-1]
    rdoc=requests.get(f'{BASE}/api/v1/documents/{doc_id}', timeout=5)
    check('get_document', lambda: (rdoc.status_code==200, f'status {rdoc.status_code}'))
    rchunks=requests.get(f'{BASE}/api/v1/documents/{doc_id}/chunks', timeout=5)
    check('get_chunks', lambda: (rchunks.status_code==200, f'status {rchunks.status_code}'))
else:
    results['get_document']=(False,'no ids')
    results['get_chunks']=(False,'no ids')

# 6. Chat sync
try:
    rchat = requests.post(f'{BASE}/api/v1/chat/chat', json={'message':'hi'}, timeout=10)
    check('chat_sync', lambda: (rchat.status_code==200, f'status {rchat.status_code}'))
except Exception as e:
    results['chat_sync']=(False,str(e))

# 7. Chat SSE (short sample)
try:
    with requests.post(f'{BASE}/api/v1/chat/chat/stream', json={'message':'hi'}, stream=True, timeout=30) as s:
        status_ok = s.status_code==200
        lines=[]
        for i,line in enumerate(s.iter_lines(decode_unicode=True)):
            if line:
                lines.append(line)
            if i>10:
                break
    check('chat_sse', lambda: (status_ok and len(lines)>0, f'lines {len(lines)}'))
except Exception as e:
    results['chat_sse']=(False,str(e))

# 8. Health
try:
    rh=requests.get(f'{BASE}/api/health', timeout=5)
    check('health', lambda: (rh.status_code==200, f'status {rh.status_code}'))
except Exception as e:
    results['health']=(False,str(e))

# Print concise report
print('VERIFICATION REPORT')
for k,(ok,info) in results.items():
    print(f'- {k}:', 'OK' if ok else 'FAIL', '-', info)

# exit code
fails = [k for k,(ok,_) in results.items() if not ok]
if fails:
    print('\nFailed:', fails)
    sys.exit(2)
else:
    print('\nAll checks passed')
    sys.exit(0)
