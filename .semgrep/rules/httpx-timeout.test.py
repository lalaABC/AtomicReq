import httpx

# ruleid: httpx-timeout
httpx.get("https://example.com/api")

# ruleid: httpx-timeout
httpx.post("https://example.com/api", json={"a": 1})

# ruleid: httpx-timeout
httpx.stream("GET", "https://example.com/api")

# ruleid: httpx-timeout
with httpx.Client() as client:
    pass

# ruleid: httpx-timeout
client = httpx.AsyncClient(base_url="https://example.com")


# ok
def ok_calls():
    httpx.get("https://example.com/api", timeout=10.0)
    httpx.post("https://example.com/api", json={}, timeout=30)
    httpx.Client(timeout=60.0)
    httpx.AsyncClient(timeout=5.0, base_url="https://example.com")
    httpx.stream("GET", "https://example.com/api", timeout=10.0)
    httpx.request("GET", "https://example.com/api", timeout=10.0)


# ok
def ok_non_request(exc: httpx.HTTPError, url: str):
    try:
        pass
    except httpx.HTTPError:
        pass
    resp = httpx.Response(200)
    _ = httpx.Timeout(5.0)
    _ = httpx.UseClientDefault
    return resp, url
