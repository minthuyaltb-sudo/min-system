# Min's Life System — offline app (GitHub Pages + Firebase)

Live: https://minthuyaltb-sudo.github.io/min-system/ (PWA; data in Firebase project `min-system`, Firestore `users/<uid>/docs/{state,money,keys}`).
No personal data in plain text in this repo. Everything personal is encrypted to the app's public key (`claude-key.json`).

## Claude: how to change Min's data
- Mobile data: Min types daily GB in the app (Me → Mobile data → Add usage, stored in state.mobIn). data/mobile.enc only holds the old txt history.
- **"update my data"** (weight / room / commute): build the JSON files as before, then
  `python3 tools/enc.py claude-key.json weight.json data/weight.enc` (same for room, commute, mobile), commit, push.
- **"add … to my system"** (feeling, task, plan, question, present…): write a list of ops to a temp file, run
  `python3 tools/inbox.py ops.json`, commit `inbox/`, push. The app applies it once when it next opens online.
  Item shapes match the app's state (e.g. feel: {id:"f<ms>",at:<ms>,done:0,mood,about,next,text}).
- App code: index.html is generated from the claude.ai artifact page + Firebase shim `fb.js` (built from entry.js with esbuild). Bump `const C=` in sw.js on each code change.
- **"reset my feelings passcode"**: inbox op `[{"t":"fpinreset"}]` (clears state.fpin; Min sets a new one on next open).
- To change one field of an item use `{"t":"set2","f":"trips","id":"bkk","where":"Bangkok","k":"route","v":[...]}` (`where` = fallback match for trips). Use `set2` (not `set`): an outdated app ignores it and the current app still applies it later.
- Never put personal data (bookings, names, places) in index.html or any plain file; only in encrypted inbox/data files.
- To add to a list inside an item (e.g. a present): `{"t":"push2","f":"trips","id":"bkk","where":"Bangkok","k":"gifts","v":{"id":"g<ms>","to":"Father","t":"Polo shirt","d":0,"b":0}}` (b:0 = to buy, b:1 = bought; d = given).
