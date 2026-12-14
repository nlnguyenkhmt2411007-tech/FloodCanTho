"""Private report-image object storage. Server-side only."""
import os
import re
from urllib.parse import urlsplit
import requests

BUCKET = "fct-report-images"
MAX_BYTES = 5 * 1024 * 1024

class StorageError(OSError):
    pass

class ObjectMissing(StorageError):
    pass

def enabled():
    mode = os.environ.get("FCT_STORAGE_BACKEND", "local").strip().lower()
    if mode not in {"local", "supabase"}:
        raise StorageError("Invalid storage backend")
    return mode == "supabase"

def config():
    url = os.environ.get("SUPABASE_URL", "").strip().rstrip("/")
    key = os.environ.get("SUPABASE_STORAGE_KEY", "").strip()
    if not re.fullmatch(r"https://[a-z0-9-]+\.supabase\.co", url):
        raise StorageError("Invalid Supabase project URL")
    if not (key.startswith("sb_secret_") or key.startswith("eyJ")):
        raise StorageError("Server-side Supabase Storage key required")
    headers = {"apikey": key}
    if key.startswith("eyJ"):
        headers["Authorization"] = "Bearer " + key
    return url + "/storage/v1", headers

def request(method, path, *, expected=(200,), missing=False, headers=None, **kwargs):
    base, auth = config()
    try:
        response = requests.request(method, base + path, headers={**auth, **(headers or {})}, timeout=(8, 30), allow_redirects=False, **kwargs)
    except requests.RequestException:
        raise StorageError("Storage network request failed") from None
    if response.status_code not in expected:
        status = response.status_code
        response.close()
        if missing and status == 404:
            raise ObjectMissing("Image not found")
        raise StorageError(f"Storage HTTP {status}")
    return response

def bucket_info():
    with request("GET", "/bucket/" + BUCKET) as response:
        try:
            data = response.json()
        except ValueError:
            raise StorageError("Invalid bucket response") from None
    if not isinstance(data, dict) or data.get("public") is not False:
        raise StorageError("Report bucket must be private")
    return data

def create_bucket():
    with request("POST", "/bucket", expected=(200, 201), json={"id": BUCKET, "name": BUCKET, "public": False, "file_size_limit": MAX_BYTES, "allowed_mime_types": ["image/jpeg"]}):
        pass

def object_path(name):
    if not isinstance(name, str) or not re.fullmatch(r"[0-9a-f]{32}\.jpg", name):
        raise StorageError("Invalid object name")
    return "/object/" + BUCKET + "/" + name

def put(name, data):
    if not isinstance(data, bytes) or not data.startswith(b"\xff\xd8") or not 0 < len(data) <= MAX_BYTES:
        raise StorageError("Invalid JPEG payload")
    with request("POST", object_path(name), expected=(200, 201), headers={"Content-Type": "image/jpeg", "x-upsert": "false"}, data=data):
        pass

def get(name):
    path = object_path(name).replace("/object/", "/object/authenticated/", 1)
    with request("GET", path, missing=True, stream=True) as response:
        chunks = bytearray()
        try:
            for chunk in response.iter_content(chunk_size=65536):
                chunks.extend(chunk)
                if len(chunks) > MAX_BYTES:
                    raise StorageError("Stored image exceeds size limit")
        except requests.RequestException:
            raise StorageError("Storage download failed") from None
        data = bytes(chunks)
        if not data.startswith(b"\xff\xd8") or not data.endswith(b"\xff\xd9"):
            raise StorageError("Stored object is not JPEG")
        return data

def remove(name):
    object_path(name)
    with request("DELETE", "/object/" + BUCKET, expected=(200, 204), json={"prefixes": [name]}):
        pass
