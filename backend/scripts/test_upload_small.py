import requests, time
p=r'C:\Users\hp\Desktop\RAG\uploaded_documents\023dd873-7852-4ca4-a512-e624f27d31a2_sample_test.txt'
start=time.time()
with open(p,'rb') as f:
    files={'file':(p.split('\\')[-1],f)}
    r=requests.post('http://127.0.0.1:8002/api/v1/documents/upload', files=files, timeout=60)
print('elapsed', time.time()-start)
print('status', r.status_code)
try:
    print(r.json())
except Exception:
    print(r.text[:1000])
