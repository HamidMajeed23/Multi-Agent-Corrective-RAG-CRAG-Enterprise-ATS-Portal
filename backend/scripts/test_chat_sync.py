import requests
url='http://127.0.0.1:8002/api/v1/chat/chat'
payload={'message':'Hello from sync test','session_id':None}
r=requests.post(url, json=payload, timeout=60)
print('status', r.status_code)
try:
    print(r.json())
except Exception:
    print(r.text[:200])
