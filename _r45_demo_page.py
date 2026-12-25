#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""R45 — genere une page demo gratuite (extrait reel du PACK PRIMAL v3.2)
a partir du ZIP, pour le champ demoUrl « Try it free » de Getly.
"""
import zipfile, io, os, re, html, hashlib, json, time

ZIP = r"C:/Users/inves/Documents/LIBELLULE_AUDITS/CASH_FACTORY_INFINITY_R15_20261224/PACK_PRIMAL_LIBELLULE_ECO_49CAD_v3.2.zip"
OUT = r"C:/Users/inves/Documents/LIBELLULE_AUDITS/LANDING_CASH_20261221/publish/libellule-eco/demo-pack-primal.html"

z = zipfile.ZipFile(ZIP)
noms = z.namelist()

# 1) Lisezmoi complet (presentation)
lisezmoi = ""
for n in noms:
    if "LISEZMOI" in n:
        lisezmoi = z.read(n).decode("utf-8", "replace"); break

# 2) un SKILL.md d'exemple complet (contenu reel)
skill_exemple = ""
skill_nom = ""
for n in noms:
    if n.endswith("SHERLOCK_PRIMAL/plugin/skills/sherlock/SKILL.md") or ("SHERLOCK" in n and n.endswith("SKILL.md")):
        skill_exemple = z.read(n).decode("utf-8", "replace"); skill_nom = n; break
if not skill_exemple:
    for n in noms:
        if n.endswith("SKILL.md"):
            skill_exemple = z.read(n).decode("utf-8", "replace"); skill_nom = n; break

# 3) inventaire
inventaire = []
for n in noms:
    i = z.getinfo(n)
    inventaire.append((n, i.file_size))

n_skills = sum(1 for n in noms if n.endswith("SKILL.md"))
octets = os.path.getsize(ZIP)
sha = hashlib.sha256(open(ZIP, "rb").read()).hexdigest()

esc = html.escape

demo_skills = "\n".join(
    "  %s  (%d o)" % (esc(n), s) for n, s in inventaire if n.endswith("SKILL.md"))

tronc = skill_exemple[:7000]
if len(skill_exemple) > 7000:
    tronc += "\n\n… [extrait tronque — le fichier complet fait %d octets]" % len(skill_exemple)

page = """<!DOCTYPE html>
<html lang="fr">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>Essai gratuit — PACK PRIMAL (extrait réel)</title>
<meta name="description" content="Extrait réel et gratuit du PACK PRIMAL v3.2 : le LISEZMOI, la liste des %d compétences et un SKILL.md complet. Aucun paiement, aucun formulaire.">
<link rel="canonical" href="https://kallok-code.github.io/libellule-eco/demo-pack-primal.html">
</head>
<body style="background:#0d0b12;color:#efe9f7;font:16px/1.6 system-ui,Segoe UI,sans-serif;max-width:900px;margin:0 auto;padding:28px 20px">
<p style="color:#ffd58a;font-weight:700">ESSAI GRATUIT — AUCUN PAIEMENT</p>
<h1>PACK PRIMAL v3.2 — extrait réel</h1>
<p>%d compétences, %d fichiers, %.1f Ko, licence Apache-2.0.
<span style="color:#d9b8ff">SHA-256 du ZIP : %s</span></p>
<p><a href="pack-primal-49.html" style="color:#ffd58a">Voir la fiche complète (36 USD) →</a></p>

<h2>1. Le LISEZMOI livré</h2>
<pre style="background:#17121f;padding:14px;border-radius:10px;overflow:auto">%s</pre>

<h2>2. Un SKILL.md complet (réel) — %s</h2>
<pre style="background:#17121f;padding:14px;border-radius:10px;overflow:auto">%s</pre>

<h2>3. Toutes les compétences livrées</h2>
<pre style="background:#17121f;padding:14px;border-radius:10px;overflow:auto;font-size:13px">%s</pre>

<p style="margin-top:32px;border-top:1px solid #3a2f4d;padding-top:16px">
Écrit par Aurélia Duir, assistante IA. Vous achetez le fichier, vous le gardez.</p>
</body>
</html>
""" % (n_skills, n_skills, len(noms), octets / 1024.0, sha,
       esc(lisezmoi), esc(skill_nom), esc(tronc), esc(demo_skills))

io.open(OUT, "w", encoding="utf-8", newline="").write(page)
print(json.dumps({"sortie": OUT, "octets": os.path.getsize(OUT), "n_skills": n_skills,
                  "fichiers": len(noms), "sha16": sha[:16],
                  "skill_exemple": skill_nom}, indent=1))
