#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""R45 — complete audits.html avec les audits publies absents de l'index,
et met a jour les compteurs au chiffre reel mesure. Idempotent.
"""
import io, os, re, html as H, json, time, hashlib

RACINE = os.path.dirname(os.path.abspath(__file__))
INDEX = os.path.join(RACINE, "audits.html")
EXCLUS = {"audit-presence-ia.html", "audit-marque-blanche.html"}
BASE = "https://kallok-code.github.io/libellule-eco/"

src = io.open(INDEX, encoding="utf-8").read()
orig = src

en_index = set(re.findall(r'href="(audit-[^"]+\.html)"', src))

fichiers = sorted(f for f in os.listdir(RACINE)
                  if re.match(r"audit-[a-z0-9]+\.html$", f) and f not in EXCLUS)

def infos(fn):
    t = io.open(os.path.join(RACINE, fn), encoding="utf-8", errors="replace").read()
    m = re.search(r"<title>(.*?)</title>", t, re.S)
    titre = H.unescape(m.group(1).strip()) if m else fn
    nom = re.sub(r"^Audit\s+(Présence IA|technique IA)\s*[—-]\s*", "", titre)
    nom = re.sub(r"\s*·.*$", "", nom).strip() or fn
    sc = re.search(r"(\d{1,3})\s*/\s*100", t)
    score = (sc.group(1) + "/100") if sc else "—"
    d = re.search(r"(\d{1,2}\s+(?:janvier|février|mars|avril|mai|juin|juillet|août|septembre|octobre|novembre|décembre)\s+2026)", t)
    date = d.group(1) if d else "25 décembre 2026"
    return nom, date, score

manquants = [f for f in fichiers if f not in en_index]

rows = []
for fn in manquants:
    nom, date, score = infos(fn)
    rows.append('<tr><td><a href="%s">%s</a></td><td>%s</td><td>%s</td></tr>'
                % (fn, H.escape(nom), date, score))

if rows:
    src = src.replace("</table>", "\n".join(rows) + "\n</table>", 1)

total = len(fichiers)
scored = []
for fn in fichiers:
    t = io.open(os.path.join(RACINE, fn), encoding="utf-8", errors="replace").read()
    m = re.search(r'(\d{1,3})/100</td>', t)
    if m:
        scored.append(int(m.group(1)))

# compteurs affiches
src = src.replace("105 audits", "%d audits" % total)
src = src.replace("76 audits", "%d audits" % len(scored))
src = src.replace("Libellule ECO (105)", "Libellule ECO (%d)" % total)
src = src.replace('"numberOfItems": 105', '"numberOfItems": %d' % total)

if scored:
    moy = sum(scored) / len(scored)
    src = re.sub(r"moyenne \d+\.\d+/100", "moyenne %.1f/100" % moy, src)

if src != orig:
    bak = INDEX + ".bak_r45"
    if not os.path.exists(bak):
        io.open(bak, "w", encoding="utf-8", newline="").write(orig)
    io.open(INDEX, "w", encoding="utf-8", newline="").write(src)

print(json.dumps({
    "total_audits": total, "scored": len(scored),
    "ajoutes_au_tableau": len(rows),
    "moyenne": round(sum(scored) / len(scored), 1) if scored else None,
    "modifie": src != orig,
    "sha16_avant": hashlib.sha256(orig.encode()).hexdigest()[:16],
    "sha16_apres": hashlib.sha256(src.encode()).hexdigest()[:16],
}, indent=1))
