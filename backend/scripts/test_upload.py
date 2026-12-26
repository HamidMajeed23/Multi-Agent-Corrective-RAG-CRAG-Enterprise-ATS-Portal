import requests
p=r'C:\Users\hp\Desktop\RAG\uploaded_documents\92dad441-3fc2-4c94-948a-1dd910a9757d_company_policies.txt'
with open(p,'rb') as f:
    files={'file':(p.split('\\')[-1],f)}
    r=requests.post('http://127.0.0.1:8002/api/v1/documents/upload', files=files)
print('status', r.status_code)
try:
    print(r.json())
except Exception:
    print(r.text[:1000])
