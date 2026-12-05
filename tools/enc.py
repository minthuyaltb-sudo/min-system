#!/usr/bin/env python3
"""Encrypt a JSON file for Min's offline app (RSA-OAEP-256 + AES-256-GCM).
usage: enc.py PUBKEY.json IN.json OUT.enc"""
import sys, json, os, base64
from cryptography.hazmat.primitives.asymmetric import rsa, padding
from cryptography.hazmat.primitives import hashes
from cryptography.hazmat.primitives.ciphers.aead import AESGCM
def b64u(s): return int.from_bytes(base64.urlsafe_b64decode(s + "=" * (-len(s) % 4)), "big")
def encrypt(jwk, data_bytes):
    pub = rsa.RSAPublicNumbers(b64u(jwk["e"]), b64u(jwk["n"])).public_key()
    key = AESGCM.generate_key(bit_length=256); iv = os.urandom(12)
    c = AESGCM(key).encrypt(iv, data_bytes, None)
    k = pub.encrypt(key, padding.OAEP(mgf=padding.MGF1(hashes.SHA256()), algorithm=hashes.SHA256(), label=None))
    e = lambda b: base64.b64encode(b).decode()
    return {"v": 1, "k": e(k), "iv": e(iv), "c": e(c)}
if __name__ == "__main__":
    jwk = json.load(open(sys.argv[1])); data = open(sys.argv[2], "rb").read()
    json.loads(data)  # must be valid JSON
    json.dump(encrypt(jwk, data), open(sys.argv[3], "w"), separators=(",", ":"))
