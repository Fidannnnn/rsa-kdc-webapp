from . import api

@api.get("/ping")
def ping():
    # tiny health check you can use while developing
    return {"ok": True, "service": "rsa-kdc-api"}
