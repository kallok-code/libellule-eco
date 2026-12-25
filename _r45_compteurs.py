#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""R45 — ajoute un compteur de trafic abacus aux pages de vente qui n'en ont pas.
Idempotent. Sauvegarde .bak_r45 avant ecriture. Aucun prix, aucun texte d'offre touche.
"""
import io, os, re, hashlib, time, json

RACINE = os.path.dirname(os.path.abspath(__file__))
PAGES = [
    "pack-primal-49.html",
    "whisper-kit.html",
    "awen-skills-pack.html",
    "kit-suivi-devis.html",
    "audit-presence-ia.html",
]

def cle(nom):
    return os.path.splitext(os.path.basename(nom))[0]

def script(k):
    return ('<script>/*compteur libellule*/(function(){try{var k="%s";'
            'fetch("https://abacus.jasoncameron.dev/hit/libellule-eco/"+k,{mode:"cors"})'
            '.catch(function(){});}catch(e){}})();</script>' % k)

rapport = []
for nom in PAGES:
    p = os.path.join(RACINE, nom)
    if not os.path.exists(p):
        rapport.append({"page": nom, "statut": "ABSENTE"})
        continue
    raw = open(p, "rb").read()
    txt = raw.decode("utf-8", errors="replace")
    if "abacus.jasoncameron.dev" in txt:
        rapport.append({"page": nom, "statut": "DEJA"}, )
        continue
    bak = p + ".bak_r45"
    if not os.path.exists(bak):
        with open(bak, "wb") as f:
            f.write(raw)
    k = cle(nom)
    bloc = script(k)
    if "</body>" in txt:
        nouveau = txt.replace("</body>", bloc + "</body>", 1)
    else:
        nouveau = txt + bloc
    with io.open(p, "w", encoding="utf-8", newline="") as f:
        f.write(nouveau)
    after = open(p, "rb").read()
    rapport.append({
        "page": nom, "statut": "AJOUTE", "cle": k,
        "avant_octets": len(raw), "apres_octets": len(after),
        "avant_sha": hashlib.sha256(raw).hexdigest()[:16],
        "apres_sha": hashlib.sha256(after).hexdigest()[:16],
        "presence_compteur": "abacus.jasoncameron.dev" in after.decode("utf-8", "replace"),
    })

out = os.path.join(RACINE, "_r45_compteurs_rapport.json")
with io.open(out, "w", encoding="utf-8") as f:
    json.dump({"date": time.strftime("%Y-%m-%dT%H:%M:%S"), "rapport": rapport}, f,
              indent=1, ensure_ascii=False)
for r in rapport:
    print(r["page"], r["statut"], r.get("cle", ""), r.get("avant_octets", ""), "->", r.get("apres_octets", ""))
print("rapport:", out)
