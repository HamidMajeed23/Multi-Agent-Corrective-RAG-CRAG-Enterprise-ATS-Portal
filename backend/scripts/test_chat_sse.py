import requests
import json

url='http://127.0.0.1:8002/api/v1/chat/stream'
payload={'message':'Hello from test','session_id':None}
with requests.post(url, json=payload, stream=True, timeout=120) as r:
    print('status', r.status_code)
    for i, line in enumerate(r.iter_lines(decode_unicode=True)):
        if line:
            print('LINE:', line)
        if i>20:
            break
