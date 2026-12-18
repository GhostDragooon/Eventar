"""Clean-room fixtures through the Supabase admin API: three users (eventar_staff, organiser_admin, no staff row). Prints nothing secret.
usage: fixtures.py create <state.json> | token <state.json> <name>   (needs SUPABASE_URL, SUPABASE_ANON_KEY, SUPABASE_SERVICE_ROLE_KEY)"""
import json, os, secrets, sys
import httpx

U, A, K = os.environ["SUPABASE_URL"], os.environ["SUPABASE_ANON_KEY"], os.environ["SUPABASE_SERVICE_ROLE_KEY"]
ADM = {"apikey": K, "Authorization": "Bearer " + K, "Prefer": "return=representation"}
ORG = "00000000-0000-0000-0000-000000000001"
USERS = {"staff": "eventar_staff", "admin": "organiser_admin", "plain": None}


def create(path):
    out = {}
    for name, role in USERS.items():
        email, pw = f"sc-{name}-{secrets.token_hex(3)}@rls-test.invalid", secrets.token_urlsafe(18)
        uid = httpx.post(U + "/auth/v1/admin/users", headers=ADM, json={"email": email, "password": pw, "email_confirm": True}).json()["id"]
        sid = None
        if role:
            sid = httpx.post(U + "/rest/v1/staff", headers=ADM, json={"email": email, "full_name": f"SC {name}", "role": role, "organisation_id": ORG, "status": "active"}).json()[0]["id"]
        out[name] = {"email": email, "pw": pw, "uid": uid, "staff_id": sid, "role": role}
    open(path, "w").write(json.dumps(out)); os.chmod(path, 0o600)


def token(path, name):
    u = json.load(open(path))[name]
    return httpx.post(U + "/auth/v1/token?grant_type=password", headers={"apikey": A}, json={"email": u["email"], "password": u["pw"]}).json()["access_token"]


if __name__ == "__main__":
    create(sys.argv[2]) if sys.argv[1] == "create" else print(token(sys.argv[2], sys.argv[3]))
