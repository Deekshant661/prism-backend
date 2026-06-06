import urllib.request
import json

req = urllib.request.Request(
    'http://localhost:8000/nav/match-schemes',
    data=b'',
    method='POST',
    headers={'Content-Type': 'application/json'},
)
r = urllib.request.urlopen(req, timeout=60)
d = json.loads(r.read())
print(f"Matched: {d['matched']}, Unmatched: {d['unmatched']}")
for res in d['results']:
    status = 'OK' if res['matched'] else 'NO'
    conf = f"{res['confidence']:.1f}%" if res['confidence'] > 0 else '--'
    scheme = (res['scheme_name'] or '--')[:60]
    print(f"  [{status}] {res['fund_name']:<35} -> {scheme} ({conf})")
