// Firebase-backed stand-in for the claude.ai artifact runtime, so the same app runs as an offline PWA.
import { initializeApp } from "firebase/app";
import { initializeAuth, indexedDBLocalPersistence, browserLocalPersistence, onAuthStateChanged,
  signInWithEmailAndPassword, createUserWithEmailAndPassword, sendPasswordResetEmail, signOut } from "firebase/auth";
import { initializeFirestore, persistentLocalCache, persistentSingleTabManager, doc, getDoc, getDocFromServer,
  setDoc, onSnapshot } from "firebase/firestore";

const CFG = window.MIN_FIREBASE;
const app = initializeApp(CFG);
const auth = initializeAuth(app, { persistence: [indexedDBLocalPersistence, browserLocalPersistence] });
let fs;
try { fs = initializeFirestore(app, { localCache: persistentLocalCache({ tabManager: persistentSingleTabManager() }) }); }
catch (e) { fs = initializeFirestore(app, {}); }

// "data/users/<uid>/<name>"  ->  users/<uid>/docs/<name>
const mapPath = p => { const m = /^data\/users\/([^/]+)\/(.+)$/.exec(p); if (!m) throw new Error("bad path " + p); return doc(fs, "users", m[1], "docs", m[2].replace(/\//g, "_")); };
const wrapSnap = s => ({ exists: s.exists(), data: () => s.data(), metadata: { fromCache: s.metadata.fromCache, hasPendingWrites: s.metadata.hasPendingWrites } });
const offlineErr = () => Object.assign(new Error("offline"), { code: "offline" });

const db = {
  doc(path) {
    const r = mapPath(path);
    return {
      onSnapshot(ok, bad) { return onSnapshot(r, { includeMetadataChanges: true }, s => ok(wrapSnap(s)), e => bad && bad(e)); },
      async get() { return wrapSnap(await getDoc(r)); },
      // Offline: queue the write in Firestore's local cache (it is sent when back online) and report "not synced" at once.
      set(data) { const p = setDoc(r, data, { mergeFields: Object.keys(data) }); if (!navigator.onLine) { p.catch(() => {}); return Promise.reject(offlineErr()); } return p; }
    };
  }
};

let resolveUser; const userReady = new Promise(r => (resolveUser = r));
const user = { id: async () => (await userReady).uid };
window.claude = { use: async name => { if (name === "db") { await userReady; return db; } if (name === "user") { await userReady; return user; } return null; } };

/* ---------- sign-in + first-run import screen ---------- */
const css = `#gate[hidden]{display:none!important}#gate{position:fixed;inset:0;z-index:9999;background:var(--bg,#f2f4f6);display:grid;place-items:center;padding:24px;font-family:-apple-system,system-ui,sans-serif;color:var(--ink,#191f28)}
#gate .box{width:min(380px,100%);background:var(--card,#fff);border-radius:24px;padding:26px 22px;box-shadow:0 8px 30px rgba(0,0,0,.08)}
#gate h1{margin:0 0 4px;font-size:24px;letter-spacing:-.02em}#gate p{margin:0 0 16px;color:var(--sub,#6b7684);font-size:14.5px;line-height:1.5}
#gate input{display:block;width:100%;box-sizing:border-box;font-size:16px;border:2px solid var(--track,#e5e8eb);border-radius:14px;padding:12px 14px;margin:0 0 10px;background:transparent;color:inherit;font-family:inherit}
#gate input:focus{outline:none;border-color:#3182f6}#gate button{width:100%;min-height:50px;border:0;border-radius:14px;font-size:16px;font-weight:800;cursor:pointer;font-family:inherit;margin-top:4px}
#gate .pri{background:#3182f6;color:#fff}#gate .sec{background:var(--track,#e8f3ff);color:#1b64da}#gate .lnk{background:none;color:var(--sub,#6b7684);font-weight:600;min-height:40px}
#gate .err{color:#e03131;font-size:14px;min-height:20px;margin:4px 0 6px}#gate label.file{display:block;text-align:center;padding:14px;border:2px dashed #3182f6;border-radius:14px;color:#1b64da;font-weight:800;cursor:pointer;margin-bottom:10px}`;
const gate = document.createElement("div"); gate.id = "gate"; gate.hidden = true;
const st = document.createElement("style"); st.textContent = css;
const mount = () => { document.head.appendChild(st); document.body.appendChild(gate); };
if (document.body) mount(); else document.addEventListener("DOMContentLoaded", mount);

const showLogin = (mode = "in") => {
  gate.hidden = false;
  gate.innerHTML = `<form class="box" id="gform"><h1>Min.system</h1><p>${mode === "in" ? "Sign in once on this device. After that it opens without internet." : "Create your account (first time only)."}</p>
    <input id="g-e" type="email" autocomplete="username" placeholder="Email" required>
    <input id="g-p" type="password" autocomplete="${mode === "in" ? "current-password" : "new-password"}" placeholder="Password (6+ characters)" minlength="6" required>
    <div class="err" id="g-err"></div>
    <button class="pri" type="submit">${mode === "in" ? "Sign in" : "Create account"}</button>
    <button class="lnk" type="button" id="g-sw">${mode === "in" ? "First time? Create account" : "I already have an account"}</button>
    ${mode === "in" ? `<button class="lnk" type="button" id="g-fg">Forgot password</button>` : ""}</form>`;
  const err = t => (gate.querySelector("#g-err").textContent = t);
  gate.querySelector("#g-sw").onclick = () => showLogin(mode === "in" ? "up" : "in");
  const fg = gate.querySelector("#g-fg"); if (fg) fg.onclick = async () => { const e = gate.querySelector("#g-e").value.trim(); if (!e) return err("Type your email first."); try { await sendPasswordResetEmail(auth, e); err("Reset email sent. Check your inbox."); } catch (x) { err("Couldn't send. Check the email."); } };
  gate.querySelector("#gform").onsubmit = async ev => { ev.preventDefault(); err("");
    if (!navigator.onLine) return err("You need internet for the first sign-in.");
    const e = gate.querySelector("#g-e").value.trim(), p = gate.querySelector("#g-p").value;
    try { mode === "in" ? await signInWithEmailAndPassword(auth, e, p) : await createUserWithEmailAndPassword(auth, e, p); }
    catch (x) { const c = x.code || ""; err(c.includes("invalid") || c.includes("wrong") || c.includes("not-found") ? "Wrong email or password." : c.includes("in-use") ? "This email already has an account. Sign in instead." : c.includes("weak") ? "Password needs 6+ characters." : "Couldn't sign in. Try again."); } };
};

const KEY = "min-system-v2", MKEY = "min-money-v1", DONE = "min-pwa-ready";
const importFile = async (u, f) => {
  const d = JSON.parse(await f.text()); if (!d.state || !Array.isArray(d.state.tasks)) throw 0;
  const s = d.state; delete s.unsynced; s.updatedAt = Date.now();
  await setDoc(doc(fs, "users", u.uid, "docs", "state"), s);
  if (d.money) { d.money.updatedAt = Date.now(); await setDoc(doc(fs, "users", u.uid, "docs", "money"), d.money); }
  localStorage.setItem(KEY, JSON.stringify(Object.assign({}, s, { unsynced: false })));
  localStorage.setItem(KEY + "-base", JSON.stringify(s));
  if (d.money) localStorage.setItem(MKEY, JSON.stringify(d.money));
  localStorage.setItem(DONE, u.uid);
};
const showImport = u => new Promise(res => {
  gate.hidden = false;
  gate.innerHTML = `<div class="box"><h1>Bring your data</h1><p>Choose the file <b>min-system-data.json</b> that Claude sent you. Your tasks, trips, feelings and money move into this app.</p>
    <label class="file">Choose file<input id="g-f" type="file" accept=".json,application/json" hidden></label><div class="err" id="g-err"></div>
    <button class="lnk" type="button" id="g-fresh">Start empty instead</button></div>`;
  const err = t => (gate.querySelector("#g-err").textContent = t);
  gate.querySelector("#g-fresh").onclick = () => { try { localStorage.removeItem(KEY); localStorage.removeItem(KEY + "-base"); } catch (e) {} res(); };
  gate.querySelector("#g-f").onchange = async ev => { const f = ev.target.files[0]; if (!f) return; err("Importing…");
    try { await importFile(u, f); location.reload();
    } catch (x) { err("That file didn't work. Choose min-system-data.json."); } };
});

let authSeen = false;
setTimeout(() => { if (!authSeen && !auth.currentUser) showLogin("in"); }, 4000);
onAuthStateChanged(auth, async u => {
  authSeen = true;
  if (!u) { showLogin("in"); return; }
  let ready = false; try { ready = localStorage.getItem(DONE) === u.uid; } catch (e) {}
  if (!ready) {
    if (!navigator.onLine) { gate.hidden = false; gate.innerHTML = `<div class="box"><h1>Almost there</h1><p>Connect to the internet once to finish setup.</p></div>`; addEventListener("online", () => location.reload(), { once: true }); return; }
    let exists = null;
    for (let i = 0; i < 4 && exists === null; i++) { try { exists = (await getDocFromServer(doc(fs, "users", u.uid, "docs", "state"))).exists(); } catch (e) { await new Promise(r => setTimeout(r, 1500)); } }
    if (exists === null) { gate.hidden = false; gate.innerHTML = `<div class="box"><h1>Can't reach your data</h1><p>Check the internet connection, then try again.</p><button class="pri" type="button" onclick="location.reload()">Try again</button></div>`; return; }
    if (!exists) await showImport(u);
    else { try { localStorage.removeItem(KEY); localStorage.removeItem(KEY + "-base"); } catch (e) {} }
    try { localStorage.setItem(DONE, u.uid); } catch (e) {}
    location.reload(); return;
  }
  gate.hidden = true; gate.innerHTML = "";
  resolveUser(u);
});

window.minSignOut = async () => { try { localStorage.removeItem(DONE); } catch (e) {} await signOut(auth); location.reload(); };

// Tap the "Synced" pill to see which account this device uses, and to sign out.
const acct = () => {
  const u = auth.currentUser; if (!u) return;
  gate.hidden = false;
  gate.innerHTML = `<div class="box"><h1>Account</h1><p>Signed in as<br><b></b></p>
    <button class="sec" type="button" id="g-close">Close</button>
    <label class="file" style="margin-top:12px">Restore from a backup file<input id="g-rf" type="file" accept=".json,application/json" hidden></label><div class="err" id="g-err"></div>
    <button class="sec" type="button" id="g-key" style="margin-top:10px">Copy key for Claude</button><textarea id="g-keytxt" readonly hidden style="width:100%;box-sizing:border-box;height:90px;margin-top:8px;font-size:12px;border-radius:12px;padding:8px;background:transparent;color:inherit"></textarea>
    <button class="lnk" type="button" id="g-out">Sign out of this device</button></div>`;
  gate.querySelector("b").textContent = u.email || "(no email)";
  gate.querySelector("#g-close").onclick = () => { gate.hidden = true; gate.innerHTML = ""; };
  gate.querySelector("#g-out").onclick = () => window.minSignOut();
  gate.querySelector("#g-rf").onchange = async ev => { const f = ev.target.files[0]; if (!f) return; const err = t => (gate.querySelector("#g-err").textContent = t);
    if (!navigator.onLine) return err("Connect to the internet first.");
    if (!confirm("Replace everything in the app with this backup file?")) return;
    err("Restoring…");
    try { await importFile(u, f); location.reload(); } catch (x) { err("That file didn't work. Choose min-system-data.json."); } };
};
document.addEventListener("click", e => { if (e.target.closest && e.target.closest("#sync")) acct(); });

/* ---------- Claude's encrypted drop: data files + inbox ----------
   Claude encrypts with this account's public key and commits to the repo; only this account can decrypt. */
const KK = "min-keys";
const b64 = s => Uint8Array.from(atob(s), c => c.charCodeAt(0));
let keysRes; const keysReady = new Promise(r => (keysRes = r));
let privKey = null, pubJwk = null;
(async () => { try { const k = JSON.parse(localStorage.getItem(KK) || "null"); if (k && k.priv) { pubJwk = k.pub; privKey = await crypto.subtle.importKey("jwk", k.priv, { name: "RSA-OAEP", hash: "SHA-256" }, false, ["decrypt"]); keysRes(); } } catch (e) {} })();
const ensureKeys = async u => {
  try {
    const r = doc(fs, "users", u.uid, "docs", "keys"); let k = null;
    try { const s = await getDoc(r); if (s.exists()) k = s.data(); } catch (e) {}
    if (!k || !k.priv) {
      if (!navigator.onLine) return;
      const kp = await crypto.subtle.generateKey({ name: "RSA-OAEP", modulusLength: 2048, publicExponent: new Uint8Array([1, 0, 1]), hash: "SHA-256" }, true, ["encrypt", "decrypt"]);
      k = { pub: await crypto.subtle.exportKey("jwk", kp.publicKey), priv: await crypto.subtle.exportKey("jwk", kp.privateKey), at: Date.now() };
      let again = null; try { const s2 = await getDocFromServer(r); if (s2.exists()) again = s2.data(); } catch (e) {}
      if (again && again.priv) k = again; else await setDoc(r, k);
    }
    localStorage.setItem(KK, JSON.stringify({ pub: k.pub, priv: k.priv }));
    pubJwk = k.pub; privKey = await crypto.subtle.importKey("jwk", k.priv, { name: "RSA-OAEP", hash: "SHA-256" }, false, ["decrypt"]);
    keysRes();
  } catch (e) {}
};
const decryptBox = async box => {
  const raw = await crypto.subtle.decrypt({ name: "RSA-OAEP" }, privKey, b64(box.k));
  const aes = await crypto.subtle.importKey("raw", raw, { name: "AES-GCM" }, false, ["decrypt"]);
  const pt = await crypto.subtle.decrypt({ name: "AES-GCM", iv: b64(box.iv) }, aes, b64(box.c));
  return JSON.parse(new TextDecoder().decode(pt));
};
const getBox = async path => { const r = await fetch(path + "?t=" + Date.now(), { cache: "no-store" }); if (!r.ok) return null; const t = await r.text(); if (!t || t === "null") return null; return decryptBox(JSON.parse(t)); };
window.minGetEnc = async name => { try { await keysReady; return await getBox("data/" + name + ".enc"); } catch (e) { return null; } };

let inboxBusy = false;
const runInbox = async () => {
  if (inboxBusy || !navigator.onLine) return; inboxBusy = true;
  try {
    await keysReady;
    const r = await fetch("inbox/index.json?t=" + Date.now(), { cache: "no-store" }); if (!r.ok) return;
    const list = await r.json(); if (!Array.isArray(list)) return;
    for (const name of list) {
      if (!window.minInboxApplied || window.minInboxApplied(name)) continue;
      try { const ops = await getBox("inbox/" + name + ".enc"); if (ops) window.minApplyInbox(name, ops); } catch (e) {}
    }
  } catch (e) {} finally { inboxBusy = false; }
};
let lastInbox = 0;
window.minOnSynced = () => { if (Date.now() - lastInbox < 20000) return; lastInbox = Date.now(); setTimeout(runInbox, 300); };
document.addEventListener("visibilitychange", () => { if (!document.hidden) { lastInbox = 0; } });
userReady.then(u => ensureKeys(u));

// account panel: copy the public key for Claude
document.addEventListener("click", async e => {
  const b = e.target.closest && e.target.closest("#g-key"); if (!b) return;
  await Promise.race([keysReady, new Promise(r => setTimeout(r, 4000))]);
  const t = pubJwk ? JSON.stringify({ kty: pubJwk.kty, n: pubJwk.n, e: pubJwk.e }) : "";
  const out = gate.querySelector("#g-keytxt"); if (!t) { if (out) { out.hidden = false; out.value = "Key not ready yet. Connect to the internet and try again."; } return; }
  try { await navigator.clipboard.writeText(t); b.textContent = "Copied! Paste it to Claude"; } catch (x) { b.textContent = "Select the text below and copy it"; }
  if (out) { out.hidden = false; out.value = t; }
});
