import json, urllib.request, urllib.error, sys
B = "http://127.0.0.1:8021"


def call(m, p, body=None, tok=None):
    h = {"content-type": "application/json"}
    if tok:
        h["authorization"] = "Bearer " + tok
    r = urllib.request.Request(B + p, method=m, data=json.dumps(body).encode() if body is not None else None, headers=h)
    try:
        return json.load(urllib.request.urlopen(r))
    except urllib.error.HTTPError as e:
        return {"HTTP": e.code, "body": e.read().decode()[:300]}


def tok(sub, role, org=None):
    return call("POST", "/auth/demo-token", {"sub": sub, "role": role, "org_id": org})["token"]


P = tok("poster-gomti", "poster", "org-demo-1c8a96")
print(json.dumps(call("GET", "/postings/mine", tok=P))[:1500])
d = call("POST", "/postings/demo-gig/rank", tok=P)
print(d["n"], d["evidence_paths"])
for r in d["results"][:2] + d["results"][-2:]:
    print(json.dumps(r)[:1000])
print([(r["alias"], r["guard_flags"]) for r in d["results"] if r["guard_flags"]])
A = tok("admin", "admin")
print(json.dumps(call("GET", "/gate/preregistered", tok=A)))
print(json.dumps(call("GET", "/gate/runs/latest", tok=A))[:3000])
print(json.dumps(call("GET", "/ledger/verify"))[:700])
