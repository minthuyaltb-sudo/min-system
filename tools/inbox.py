#!/usr/bin/env python3
"""Queue changes for Min's app. The app applies each inbox file once (tracked in state.doneAt["_ib_<name>"]).
usage: inbox.py OPS.json   (OPS = list of ops)
ops:  {"t":"add","f":"feels|tasks|plans|qs|ach|trips|res","v":{...item with unique "id"...}}
      {"t":"set","f":"trips","id":"bkk","k":"gifts","v":[...]}   (replace one key of an item)
      {"t":"del","f":"tasks","id":"t123"}"""
import sys, json, time, os
sys.path.insert(0, os.path.dirname(__file__))
from enc import encrypt
root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
ops = json.load(open(sys.argv[1])); assert isinstance(ops, list) and ops
name = time.strftime("%Y%m%d-%H%M%S")
jwk = json.load(open(os.path.join(root, "claude-key.json")))
json.dump(encrypt(jwk, json.dumps(ops, ensure_ascii=False).encode()), open(os.path.join(root, "inbox", name + ".enc"), "w"), separators=(",", ":"))
idx_p = os.path.join(root, "inbox", "index.json"); idx = json.load(open(idx_p))
idx.append(name); json.dump(idx[-60:], open(idx_p, "w"))
print(name)
