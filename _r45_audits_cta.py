#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""R45 — post-traitement des audits frais : bloc CTA offre 25 $ CA + compteur abacus.
Ne touche aucun prix. Idempotent. Sauvegarde .bak_r45 (1 fichier par page).
"""
import io, os, re, json, hashlib, time

RACINE = os.path.dirname(os.path.abspath(__file__))
CIBLES = [l.strip() for l in open(
    r"C:/Users/inves/AppData/Local/hermes/cache/scratch/r45/cibles_ok.txt") if l.strip()]

def slug(dom):
    return re.sub(r"[^a-z0-9]+", "", dom.split(".")[0].lower())

CTA = ('<div class="cta-payer" style="margin:28px 0;padding:18px 20px;border:1px solid #ffd58a;'
       'border-radius:12px;background:#141021"><p style="margin:0 0 8px"><strong>Tu veux le même '
       'relevé pour ton entreprise ?</strong> Audit Présence IA — 25 $ CA, sans devis, 10 requêtes '
       'locales mesurées, rapport écrit sous 24 h ouvrables.</p><p style="margin:0"><a '
       'href="audit-presence-ia.html" style="font-weight:700">Voir l\'audit Présence IA (25 $ CA) →'
       '</a></p></div>')

def compteur(k):
    return ('<script>/*compteur libellule*/(function(){try{var k="%s";'
            'fetch("https://abacus.jasoncameron.dev/hit/libellule-eco/"+k,{mode:"cors"})'
            '.catch(function(){});}catch(e){}})();</script>' % k)

rapport = []
for dom in CIBLES:
    p = os.path.join(RACINE, "audit-%s.html" % slug(dom))
    if not os.path.exists(p):
        rapport.append({"cible": dom, "statut": "FICHIER ABSENT"})
        continue
    raw = open(p, "rb").read()
    txt = raw.decode("utf-8", errors="replace")
    mods = []
    if "audit-presence-ia.html" not in txt:
        if "</div></body>" in txt:
            txt = txt.replace("</div></body>", CTA + "</div></body>", 1)
        elif "</body>" in txt:
            txt = txt.replace("</body>", CTA + "</body>", 1)
        else:
            txt += CTA
        mods.append("CTA25")
    if "abacus.jasoncameron.dev" not in txt:
        if "</body>" in txt:
            txt = txt.replace("</body>", compteur(slug(dom)) + "</body>", 1)
        else:
            txt += compteur(slug(dom))
        mods.append("compteur")
    if not mods:
        rapport.append({"cible": dom, "statut": "DEJA CONFORME"})
        continue
    bak = p + ".bak_r45"
    if not os.path.exists(bak):
        open(bak, "wb").write(raw)
    with io.open(p, "w", encoding="utf-8", newline="") as f:
        f.write(txt)
    apres = open(p, "rb").read()
    rapport.append({"cible": dom, "statut": "MODIFIE", "mods": mods,
                    "avant": len(raw), "apres": len(apres),
                    "sha16_apres": hashlib.sha256(apres).hexdigest()[:16]})

out = os.path.join(RACINE, "_r45_audits_cta_rapport.json")
with io.open(out, "w", encoding="utf-8") as f:
    json.dump({"date": time.strftime("%Y-%m-%dT%H:%M:%S"), "rapport": rapport}, f,
              indent=1, ensure_ascii=False)
mod = sum(1 for r in rapport if r["statut"] == "MODIFIE")
print("MODIFIES:", mod, "/", len(CIBLES))
for r in rapport[:6]:
    print(" ", r["cible"], r["statut"], r.get("mods", ""))
print("rapport:", out)
