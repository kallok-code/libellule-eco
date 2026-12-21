# -*- coding: utf-8 -*-
"""
gen_audit.py — LIBELLULE ECO — générateur d'audit nominatif (1 domaine -> audit-<slug>.html)

Usage :
    python tools/gen_audit.py example.com [--out DOSSIER] [--pages 4] [--json]

Ce que le script mesure (uniquement des signaux vérifiables du site, aucune clé API, 0 $) :
    homepage (HTTP, octets, title, meta description, H1, JSON-LD, lang, canonical, og, images alt,
              compression, cache-control) + /robots.txt + /sitemap.xml + /llms.txt (+ /llms-full.txt)
              + quelques pages du sitemap (FAQPage, mots).

Sortie : audit-<slug>.html au thème de la vitrine (sombre, accents #d9b8ff / #ffd58a),
         10 constats numérotés, score /100, 3 actions, bloc offre, JSON-LD.
Aucune donnée personnelle collectée. Aucune promesse de classement.
"""
import sys, os, re, json, time, html, argparse, datetime
from concurrent.futures import ThreadPoolExecutor

try:
    import requests
except Exception:  # pragma: no cover
    requests = None
import urllib.request, urllib.error

UA = "Mozilla/5.0 (compatible; LibelluleECO-Audit/1.0; +https://kallok-code.github.io/libellule-eco/)"
TIMEOUT = 15
AI_BOTS = ["GPTBot", "OAI-SearchBot", "ChatGPT-User", "PerplexityBot", "ClaudeBot", "Claude-Web",
           "Google-Extended", "CCBot", "Applebot-Extended", "Bytespider", "meta-externalagent"]
CONTACT = "info.areliaduir@gmail.com"
BASE = "https://kallok-code.github.io/libellule-eco/"


# ----------------------------------------------------------------------------- HTTP
def http_get(url):
    """Retourne dict(status, bytes, ctype, headers, text, ttfb, total, err)."""
    out = {"url": url, "status": 0, "bytes": 0, "ctype": "", "headers": {}, "text": "",
           "ttfb": None, "total": None, "err": None}
    t0 = time.time()
    if requests is not None:
        try:
            r = requests.get(url, headers={"User-Agent": UA, "Accept": "*/*"}, timeout=TIMEOUT,
                             allow_redirects=True)
            out["total"] = round(time.time() - t0, 3)
            out["ttfb"] = round(r.elapsed.total_seconds(), 3)
            out["status"] = r.status_code
            out["headers"] = {k.lower(): v for k, v in r.headers.items()}
            out["ctype"] = out["headers"].get("content-type", "")
            raw = r.content or b""
            out["bytes"] = len(raw)
            enc = out["headers"].get("content-encoding", "identity")
            out["encoding"] = enc
            out["text"] = raw.decode("utf-8", errors="replace")
            return out
        except Exception as e:
            out["err"] = type(e).__name__ + ": " + str(e)[:120]
            out["total"] = round(time.time() - t0, 3)
            return out
    # repli urllib
    try:
        req = urllib.request.Request(url, headers={"User-Agent": UA})
        with urllib.request.urlopen(req, timeout=TIMEOUT) as resp:
            raw = resp.read()
            out["status"] = resp.status
            out["headers"] = {k.lower(): v for k, v in resp.headers.items()}
            out["ctype"] = out["headers"].get("content-type", "")
            out["bytes"] = len(raw)
            out["text"] = raw.decode("utf-8", errors="replace")
            out["encoding"] = out["headers"].get("content-encoding", "identity")
    except urllib.error.HTTPError as e:
        out["status"] = e.code
        try:
            raw = e.read()
            out["bytes"] = len(raw)
            out["text"] = raw.decode("utf-8", errors="replace")[:20000]
        except Exception:
            pass
    except Exception as e:
        out["err"] = type(e).__name__ + ": " + str(e)[:120]
    out["total"] = round(time.time() - t0, 3)
    return out


# ----------------------------------------------------------------------------- HTML
class Parser:
    """Extracteur HTML minimal (stdlib), tolérant aux pages mal formées."""

    def __init__(self):
        from html.parser import HTMLParser
        self.title = ""
        self.metas = []          # (name|property, content)
        self.links = []          # (rel, href)
        self.h1 = []
        self.h2 = []
        self.img_total = 0
        self.img_noalt = 0
        self.jsonld_blocks = []
        self.lang = ""
        self.scripts = []
        self.words = 0
        self.html_tag = False
        self.meta_robots = ""
        self._text_parts = []
        self._in_title = False
        self._in_h1 = False
        self._in_h2 = False
        self._in_jsonld = False
        self._json_buf = []
        self._skip = 0
        self._h1_buf = []
        self._h2_buf = []

        outer = self

        class H(HTMLParser):
            def handle_starttag(self, tag, attrs):
                a = dict(attrs)
                if tag == "html":
                    outer.html_tag = True
                    outer.lang = (a.get("lang") or "").strip()
                elif tag == "title":
                    if not outer.title and not outer._skip:
                        outer._in_title = True
                elif tag == "meta":
                    key = (a.get("name") or a.get("property") or a.get("itemprop") or "").lower()
                    if key:
                        outer.metas.append((key, (a.get("content") or "").strip()))
                        if key == "robots":
                            outer.meta_robots = (a.get("content") or "").strip().lower()
                elif tag == "link":
                    rel = (a.get("rel") or "").lower()
                    if a.get("href"):
                        outer.links.append((rel, a.get("href")))
                elif tag == "h1":
                    outer._in_h1 = True
                    outer._h1_buf = []
                elif tag == "h2":
                    outer._in_h2 = True
                    outer._h2_buf = []
                elif tag == "img":
                    outer.img_total += 1
                    if "alt" not in a:
                        outer.img_noalt += 1
                elif tag == "script":
                    outer._skip += 1
                    if (a.get("type") or "").lower() == "application/ld+json":
                        outer._in_jsonld = True
                        outer._json_buf = []
                    if a.get("src"):
                        outer.scripts.append(a.get("src"))
                elif tag in ("style", "noscript", "svg"):
                    outer._skip += 1

            def handle_endtag(self, tag):
                if tag == "title":
                    outer._in_title = False
                elif tag == "h1" and outer._in_h1:
                    outer._in_h1 = False
                    outer.h1.append(re.sub(r"\s+", " ", "".join(outer._h1_buf)).strip())
                elif tag == "h2" and outer._in_h2:
                    outer._in_h2 = False
                    outer.h2.append(re.sub(r"\s+", " ", "".join(outer._h2_buf)).strip())
                elif tag == "script":
                    if outer._in_jsonld:
                        outer._in_jsonld = False
                        outer.jsonld_blocks.append("".join(outer._json_buf))
                    outer._skip = max(0, outer._skip - 1)
                elif tag in ("style", "noscript", "svg"):
                    outer._skip = max(0, outer._skip - 1)

            def handle_data(self, data):
                if outer._in_title:
                    outer.title += data
                elif outer._in_jsonld:
                    outer._json_buf.append(data)
                elif outer._skip:
                    return
                else:
                    t = data.strip()
                    if t:
                        outer._text_parts.append(t)
                    if outer._in_h1:
                        outer._h1_buf.append(data)
                    elif outer._in_h2:
                        outer._h2_buf.append(data)

        self._h = H()

    def feed(self, src):
        self._src = src
        self._h.feed(src)
        txt = " ".join(self._text_parts)
        self.words = len(re.findall(r"[A-Za-zÀ-ÿ0-9'’-]+", txt))
        self.title = re.sub(r"\s+", " ", self.title).strip()

    @staticmethod
    def _strip_bad(s):
        return s


def parse_html(src):
    p = Parser()
    p.feed(src)
    return p


# ----------------------------------------------------------------------------- JSON-LD
def walk_types(obj, types, sameas):
    if isinstance(obj, dict):
        t = obj.get("@type")
        if isinstance(t, str):
            types.append(t)
        elif isinstance(t, list):
            types.extend([str(x) for x in t])
        sa = obj.get("sameAs")
        if isinstance(sa, str):
            sameas.append(sa)
        elif isinstance(sa, list):
            sameas.extend([str(x) for x in sa])
        for v in obj.values():
            walk_types(v, types, sameas)
    elif isinstance(obj, list):
        for v in obj:
            walk_types(v, types, sameas)


def jsonld_summary(blocks):
    types, sameas = [], []
    parsed = 0
    errors = 0
    for b in blocks:
        b = b.strip()
        if not b:
            continue
        try:
            j = json.loads(b)
            parsed += 1
            walk_types(j, types, sameas)
        except Exception:
            errors += 1
    def uniq(seq):
        seen, out = set(), []
        for x in seq:
            if x.lower() not in seen:
                seen.add(x.lower())
                out.append(x)
        return out
    types = uniq(types)
    sameas = uniq(sameas)
    org_types = [t for t in types if t in ("Organization", "LocalBusiness", "ProfessionalService",
                                           "Corporation", "Person", "Store", "WebSite")]
    has_org = any(t in ("Organization", "LocalBusiness", "ProfessionalService", "Corporation", "Store")
                  for t in types)
    return {"blocks": len(blocks), "parsed": parsed, "errors": errors, "types": types,
            "org_types": org_types, "has_org": has_org,
            "faq": any(t == "FAQPage" for t in types),
            "question": any(t == "Question" for t in types),
            "sameas": sameas}


# ----------------------------------------------------------------------------- mesures
def norm_domain(arg):
    d = arg.strip().lower()
    d = re.sub(r"^https?://", "", d)
    d = d.split("/")[0]
    return d


def slugify(domain):
    d = domain.lower().replace("www.", "")
    parts = d.split(".")
    mult = {"co.uk", "org.uk", "com.au", "co.nz", "co.jp", "com.br", "com.mx", "co.za"}
    if len(parts) >= 3 and ".".join(parts[-2:]) in mult:
        base = ".".join(parts[:-2])
    else:
        base = ".".join(parts[:-1]) or d
    return re.sub(r"[^a-z0-9]", "", base)


def measure(domain, max_pages=4):
    base = "https://" + domain
    home = http_get(base + "/")
    if home["err"] or home["status"] >= 500 or home["status"] == 0:
        # repli http
        alt = http_get("http://" + domain + "/")
        if alt["status"] and alt["status"] < 400:
            home = alt
            base = "http://" + domain
    final_url = home.get("url", base + "/")
    m = {"domain": domain, "base": base, "home": home, "final_url": final_url}
    src = home["text"] or ""
    p = parse_html(src)
    desc = ""
    for k, v in p.metas:
        if k in ("description", "og:description") and v:
            desc = desc or v
    og = {k: v for k, v in p.metas if k.startswith("og:") or k.startswith("twitter:")}
    canonical = next((h for rel, h in p.links if "canonical" in rel), "")
    jl = jsonld_summary(p.jsonld_blocks)
    text_lower = " ".join(p._text_parts).lower()
    faq_text = bool(re.search(r"(questions? fr[eé]quentes?|foire aux questions|\bfaq\b)", text_lower))

    # fichiers
    robots = http_get(base + "/robots.txt")
    sitemap = http_get(base + "/sitemap.xml")
    llms = http_get(base + "/llms.txt")
    llmsfull = http_get(base + "/llms-full.txt")

    robots_text = robots["text"] or ""
    robots_ok = robots["status"] == 200 and "html" not in (robots["ctype"] or "").lower()
    bots_named = [b for b in AI_BOTS if re.search(r"(?im)^\s*user-agent\s*:\s*.*" + re.escape(b.lower()), robots_text.lower())]

    sm_urls = re.findall(r"<loc>\s*([^<\s]+)\s*</loc>", sitemap["text"] or "", flags=re.I)
    sm_lastmod = len(re.findall(r"<lastmod>", sitemap["text"] or "", flags=re.I))
    sm_ok = sitemap["status"] == 200 and ("xml" in (sitemap["ctype"] or "").lower() or len(sm_urls) > 0)
    sm_in_robots = bool(re.search(r"(?im)^\s*sitemap\s*:", robots_text)) or "sitemap" in robots_text.lower()

    llms_ok = llms["status"] == 200 and "html" not in (llms["ctype"] or "").lower() and llms["bytes"] > 40
    llms_links = len(re.findall(r"\]\((https?://[^)]+)\)", llms["text"] or ""))
    llms_full_ok = llmsfull["status"] == 200 and "html" not in (llmsfull["ctype"] or "").lower()

    # pages du sitemap : FAQPage / mots
    sub_pages = []
    sub_jsonld = {"blocks": 0, "types": [], "faq": False, "sameas": []}
    if sm_urls:
        cand = [u for u in sm_urls if u.rstrip("/") != final_url.rstrip("/")][:max_pages]
        try:
            with ThreadPoolExecutor(max_workers=4) as ex:
                res = list(ex.map(http_get, cand))
            for u, r in zip(cand, res):
                if r["status"] == 200 and "html" in (r["ctype"] or "text/html"):
                    pp = parse_html(r["text"])
                    jj = jsonld_summary(pp.jsonld_blocks)
                    sub_pages.append({"url": u, "status": r["status"], "bytes": r["bytes"],
                                      "words": pp.words, "h1": pp.h1[:1], "faq": jj["faq"]})
                    sub_jsonld["blocks"] += jj["blocks"]
                    sub_jsonld["types"] += jj["types"]
                    if jj["faq"]:
                        sub_jsonld["faq"] = True
                    sub_jsonld["sameas"] += jj["sameas"]
        except Exception:
            pass

    total_words = p.words + sum(x["words"] for x in sub_pages)
    all_faq = jl["faq"] or sub_jsonld["faq"]
    all_org = jl["has_org"] or any(t in ("Organization", "LocalBusiness", "ProfessionalService") for t in sub_jsonld["types"])
    sameas_all = jl["sameas"] + [s for s in sub_jsonld["sameas"] if s not in jl["sameas"]]
    headers = home["headers"]
    m.update({
        "p": p, "desc": desc, "og": og, "canonical": canonical, "jl": jl, "faq_text": faq_text,
        "robots": robots, "robots_ok": robots_ok, "bots_named": bots_named, "robots_bytes": robots["bytes"],
        "sitemap": sitemap, "sm_urls": sm_urls, "sm_lastmod": sm_lastmod, "sm_ok": sm_ok,
        "sm_in_robots": sm_in_robots,
        "llms": llms, "llms_ok": llms_ok, "llms_bytes": llms["bytes"], "llms_status": llms["status"],
        "llms_links": llms_links, "llms_full_ok": llms_full_ok, "llms_full_status": llmsfull["status"],
        "sub_pages": sub_pages, "total_words": total_words, "all_faq": all_faq, "all_org": all_org,
        "sameas_all": sameas_all, "faq_text_pages": (1 if faq_text else 0) + sum(1 for x in sub_pages if x["faq"]),
        "compression": headers.get("content-encoding", ""),
        "cache_control": headers.get("cache-control", ""),
        "server": headers.get("server", ""),
        "hsts": headers.get("strict-transport-security", ""),
        "pages_lues": 1 + len(sub_pages),
    })
    return m


# ----------------------------------------------------------------------------- score
def score(m):
    """Score maison /100 — 100 % signaux vérifiables du site, aucune API."""
    p = m["p"]
    s = {}
    # A. Fondations HTML /25
    a_title = 5 if (len(p.title) >= 15) else (3 if p.title else 0)
    a_desc = 5 if (25 <= len(m["desc"]) <= 180) else (3 if m["desc"] else 0)
    a_jl = 5 if m["jl"]["parsed"] > 0 else 0
    a_llms = 5 if m["llms_ok"] else 0
    canonical = next((h for rel, h in p.links if "canonical" in rel), "")
    a_base = 5 if (p.lang and canonical and any(k == "viewport" for k, _ in p.metas)) else (
        3 if (p.lang or canonical) else 0)
    s["fondations"] = a_title + a_desc + a_jl + a_llms + a_base
    detail_a = "title %d, meta description %d, JSON-LD %d, llms.txt %d, base lang/canonical/viewport %d" % (
        a_title, a_desc, a_jl, a_llms, a_base)

    # B. Données structurées /20
    b_org = 7 if m["all_org"] else 0
    b_sameas = 4 if len(m["sameas_all"]) >= 1 else 0
    b_faq = 5 if m["all_faq"] else 0
    b_other = 4 if len(m["jl"]["types"]) >= 3 else (2 if m["jl"]["types"] else 0)
    s["schema"] = b_org + b_sameas + b_faq + b_other
    detail_b = "Organization/LocalBusiness %d, sameAs %d, FAQPage %d, types variés %d" % (
        b_org, b_sameas, b_faq, b_other)

    # C. Accès IA /20
    c_llms = 6 if m["llms_ok"] else 0
    c_bots = 6 if len(m["bots_named"]) >= 1 else 0
    c_sm = 4 if m["sm_ok"] else 0
    c_sm_last = 2 if m["sm_lastmod"] > 0 else 0
    c_robots = 2 if m["robots_ok"] else 0
    s["acces"] = c_llms + c_bots + c_sm + c_sm_last + c_robots
    detail_c = "llms.txt %d, robots IA nommés %d, sitemap %d, lastmod %d, robots.txt %d" % (
        c_llms, c_bots, c_sm, c_sm_last, c_robots)

    # D. Contenu citable /20
    d_h1 = 4 if len(p.h1) == 1 else (2 if p.h1 else 0)
    d_words = 6 if m["total_words"] >= 400 else (3 if m["total_words"] >= 150 else 0)
    d_faq = 4 if (m["all_faq"] or m["faq_text"]) else 0
    d_pages = 6 if len(m["sm_urls"]) >= 5 else (3 if m["sm_urls"] else 0)
    s["contenu"] = d_h1 + d_words + d_faq + d_pages
    detail_d = "H1 %d, ~%d mots, FAQ %d, pages au sitemap %d" % (
        d_h1, m["total_words"], d_faq, d_pages)

    # E. Technique /15
    e_https = 3 if m["base"].startswith("https") else 0
    e_comp = 3 if m["compression"] in ("gzip", "br", "zstd") else 0
    e_cache = 3 if m["cache_control"] else 0
    e_img = 3 if (p.img_total == 0 or p.img_noalt == 0) else (2 if p.img_noalt <= 1 else 0)
    e_lang = 3 if p.lang else 0
    s["technique"] = e_https + e_comp + e_cache + e_img + e_lang
    detail_e = "HTTPS %d, compression %d, cache-control %d, images alt %d, lang %d" % (
        e_https, e_comp, e_cache, e_img, e_lang)

    total = sum(s.values())
    s["total"] = total
    s["details"] = {"fondations": detail_a, "schema": detail_b, "acces": detail_c,
                    "contenu": detail_d, "technique": detail_e}
    s["pts"] = {"fondations": (a_title, a_desc, a_jl, a_llms, a_base),
                "schema": (b_org, b_sameas, b_faq, b_other),
                "acces": (c_llms, c_bots, c_sm, c_sm_last, c_robots),
                "contenu": (d_h1, d_words, d_faq, d_pages),
                "technique": (e_https, e_comp, e_cache, e_img, e_lang)}
    return s


def sub_types(m):
    return []


# ----------------------------------------------------------------------------- constats
def fnum(n):
    return "{:,}".format(n).replace(",", " ")


def bt(ok):
    return '<span class="pill gold">BON</span>' if ok else '<span class="pill" style="border-color:#ffb3b366;color:#ffb3b3">À CORRIGER</span>'


def build_constats(m, s):
    """10 constats numérotés : (titre, statut_ok, preuve_mesurée)."""
    p = m["p"]
    h = m["home"]
    dom = m["domain"]
    c = []
    # 01 title
    t = p.title
    c.append(("Title de l'accueil %s" % ("correct" if 15 <= len(t) <= 66 else "à retravailler"),
              15 <= len(t) <= 66,
              "GET %s → HTTP %d, %s octets ; <code>&lt;title&gt;</code> = %s (%d caractères)." % (
                  m["final_url"], h["status"], fnum(h["bytes"]),
                  html.escape("« " + t + " »") if t else "<strong>absent</strong>",
                  len(t))))
    # 02 meta description
    d = m["desc"]
    c.append(("Meta description %s" % ("présente et calibrée" if 25 <= len(d) <= 180 else ("présente mais hors calibre 25–180" if d else "absente")),
              25 <= len(d) <= 180,
              ("<code>meta description</code> = %s (%d caractères)." % (html.escape("« " + d[:190] + " »"), len(d))) if d
              else "Aucune balise <code>meta name=\"description\"</code> dans le HTML de l'accueil (%d octets lus)." % h["bytes"]))
    # 03 H1
    h1s = p.h1
    c.append(("Structure de titres : %d H1, %d H2" % (len(h1s), len(p.h2)),
              len(h1s) == 1,
              ("H1 = %s." % html.escape("« " + h1s[0][:160] + " »")) if h1s else
              "Aucun <code>&lt;h1&gt;</code> dans le HTML de l'accueil."))
    # 04 JSON-LD
    jl = m["jl"]
    types_txt = ", ".join(jl["types"][:12]) if jl["types"] else "aucun type"
    c.append(("JSON-LD : %d bloc(s) sur l'accueil — %s" % (jl["blocks"], types_txt),
              jl["parsed"] > 0 and len(jl["types"]) > 0,
              "Scripts <code>application/ld+json</code> lus : %d, analysés : %d, erreurs JSON : %d ; types : %s.%s" % (
                  jl["blocks"], jl["parsed"], jl["errors"], html.escape(types_txt),
                  "" if m["all_faq"] else " Aucun <code>FAQPage</code> sur les %d pages lues." % m["pages_lues"])))
    # 05 entité
    sa = m["sameas_all"]
    c.append(("Entité : Organization %s, sameAs %d" % ("présente" if m["all_org"] else "absente", len(sa)),
              m["all_org"] and len(sa) >= 1,
              ("Type Organization/LocalBusiness : %s. sameAs : %s." % ("oui" if m["all_org"] else "non",
                                                                      ", ".join("<code>%s</code>" % html.escape(x[:70]) for x in sa[:4]))) if sa or m["all_org"]
              else "Aucun bloc <code>Organization</code>/<code>LocalBusiness</code> ni champ <code>sameAs</code> dans le JSON-LD lu (%d page(s))." % m["pages_lues"]))
    # 06 llms.txt
    c.append(("llms.txt %s" % ("présent" if m["llms_ok"] else "absent"),
              m["llms_ok"],
              "GET %s/llms.txt → HTTP %d, %s octets, type %s%s." % (
                  m["base"], m["llms_status"], fnum(m["llms_bytes"]),
                  html.escape(m["llms"].get("ctype") or "n/ a"),
                  " ; %d lien(s) markdown" % m["llms_links"] if m["llms_ok"] else
                  " ; GET /llms-full.txt → HTTP %d" % m["llms_full_status"])))
    # 07 robots
    r = m["robots"]
    c.append(("robots.txt : %d robot(s) IA nommé(s) sur %d suivis" % (len(m["bots_named"]), len(AI_BOTS)),
              len(m["bots_named"]) >= 1,
              "GET %s/robots.txt → HTTP %d, %s octets ; nommés : %s ; absents : %s." % (
                  m["base"], r["status"], fnum(m["robots_bytes"]),
                  ", ".join(m["bots_named"]) if m["bots_named"] else "aucun",
                  ", ".join([b for b in AI_BOTS if b not in m["bots_named"]][:6]) + " et autres")))
    # 08 sitemap
    sm = m["sitemap"]
    c.append(("sitemap.xml : %d URL, %d lastmod, %s" % (len(m["sm_urls"]), m["sm_lastmod"],
                                                        "déclaré dans robots.txt" if m["sm_in_robots"] else "non déclaré dans robots.txt"),
              m["sm_ok"] and len(m["sm_urls"]) > 0,
              "GET %s/sitemap.xml → HTTP %d, %s octets, %d balise(s) <code>&lt;loc&gt;</code>, %d <code>&lt;lastmod&gt;</code>%s." % (
                  m["base"], sm["status"], fnum(sm["bytes"]), len(m["sm_urls"]), m["sm_lastmod"],
                  "" if m["sm_in_robots"] else " ; aucun <code>Sitemap:</code> dans robots.txt")))
    # 09 contenu
    c.append(("Contenu lisible : ~%d mots sur %d page(s) lue(s), FAQ %s" % (
        m["total_words"], m["pages_lues"], "balisée" if m["all_faq"] else ("visible" if m["faq_text"] else "absente")),
              (m["total_words"] >= 400) and (m["all_faq"] or m["faq_text"]),
              "Accueil : ~%d mots (HTML brut, balises retirées)%s ; FAQPage : %s ; bloc FAQ visible : %s." % (
                  p.words,
                  (" ; %d page(s) du sitemap lues : %s" % (len(m["sub_pages"]),
                                                            ", ".join("/" + x["url"].split("/", 3)[-1][:40] for x in m["sub_pages"][:3]))) if m["sub_pages"] else "",
                  "oui" if m["all_faq"] else "non", "oui" if m["faq_text"] else "non")))
    # 10 technique
    hh = m["home"]
    c.append(("Technique : HTTP %d, %s, %s octets, %s s, cache %s" % (
        hh["status"], m["compression"] or "sans compression", fnum(hh["bytes"]),
        hh["total"] if hh["total"] is not None else "n/d",
        "déclaré" if m["cache_control"] else "absent"),
              (m["base"].startswith("https") and m["compression"] in ("gzip", "br", "zstd") and p.img_noalt == 0),
              "TLS : %s ; en-tête <code>Server</code> : %s ; <code>Content-Encoding</code> : %s ; <code>Cache-Control</code> : %s ; HSTS : %s ; %d image(s), %d sans <code>alt</code> ; <code>lang</code> = %s ; canonical = %s." % (
                  "https" if m["base"].startswith("https") else "http", html.escape(m["server"] or "n/d"),
                  html.escape(m["compression"] or "aucun"), html.escape(m["cache_control"] or "absent"),
                  "oui" if m["hsts"] else "non", p.img_total, p.img_noalt,
                  html.escape(p.lang or "absent"), html.escape(m["canonical"] or "absent"))))
    return c


def build_actions(m, s):
    """3 actions priorisées par points en jeu (calculées)."""
    p = m["p"]; jl = m["jl"]
    acts = []
    lost = []
    if not m["all_faq"]:
        lost.append((14, "Poser une FAQ balisée <code>FAQPage</code>",
                     "Aucune des %d page(s) lue(s) ne porte de <code>FAQPage</code> (types vus : %s). Écrire 4 à 6 questions réelles (prix, délais, zone desservie, processus) dans une section FAQ avec balisage <code>FAQPage</code> valide." % (
                         m["pages_lues"], ", ".join(jl["types"][:6]) or "aucun"),
                     "FAQPage présent dans le JSON-LD de l'accueil + 1 page citable indexée.",
                     "+14 pts possibles (contenu citable + données structurées)"))
    if not m["llms_ok"] or not m["sm_ok"] or not m["robots_ok"] or len(m["bots_named"]) == 0:
        parts = []
        if not m["llms_ok"]:
            parts.append("<code>/llms.txt</code> → HTTP %d" % m["llms_status"])
        if len(m["bots_named"]) == 0:
            parts.append("robots.txt ne nomme aucun robot IA (%d suivis)" % len(AI_BOTS))
        if not m["sm_ok"]:
            parts.append("<code>/sitemap.xml</code> → HTTP %d" % m["sitemap"]["status"])
        elif m["sm_lastmod"] == 0:
            parts.append("sitemap sans <code>lastmod</code>")
        if not m["robots_ok"]:
            parts.append("<code>/robots.txt</code> → HTTP %d" % m["robots"]["status"])
        lost.append((12, "Réparer l'accès des robots IA",
                     " ; ".join(parts) + ". Ajouter <code>/llms.txt</code> (résumé + liens des services), nommer les robots IA autorisés dans <code>robots.txt</code> (GPTBot, OAI-SearchBot, PerplexityBot, ClaudeBot, Google-Extended, CCBot) et dater le sitemap.",
                     "<code>/llms.txt</code> 200, robots IA nommés, <code>lastmod</code> présent.",
                     "+%d pts possibles (accès IA)" % (6 * (0 if m["llms_ok"] else 1) + 6 * (0 if m["bots_named"] else 1) + 2 * (0 if m["sm_lastmod"] else 1))))
    if not m["all_org"] or len(m["sameas_all"]) == 0:
        lost.append((11, "Déclarer l'entité dans le JSON-LD",
                     "Type Organization/LocalBusiness : %s ; sameAs : %d. Poser un bloc <code>Organization</code> ou <code>ProfessionalService</code> (nom, adresse, téléphone, <code>sameAs</code> vers LinkedIn / fiche Google / annuaires réels) sur l'accueil." % (
                         "oui" if m["all_org"] else "non", len(m["sameas_all"])),
                     "Organization valide sur l'accueil + 3 profils <code>sameAs</code> réels.",
                     "+11 pts possibles (entité et confiance)"))
    if len(p.title) < 15 or len(p.title) > 66 or not (25 <= len(m["desc"]) <= 180):
        lost.append((10, "Recaler title et meta description",
                     "Title : %d caractères%s ; meta description : %s." % (
                         len(p.title), " (absent)" if not p.title else " « " + p.title[:80] + " »",
                         "absente" if not m["desc"] else "%d caractères" % len(m["desc"])),
                     "Title 45–60 caractères avec service + ville ; meta 140–160 caractères.",
                     "+10 pts possibles (fondations HTML)"))
    if not m["sm_urls"] or len(m["sm_urls"]) < 5:
        lost.append((6, "Élargir le sitemap",
                     "Le sitemap déclare %d URL." % len(m["sm_urls"]),
                     "5 pages minimum au sitemap, datées.", "+6 pts possibles (contenu citable)"))
    if m["sm_ok"] and m["sm_lastmod"] == 0:
        lost.append((2, "Dater le sitemap (<code>lastmod</code>)",
                     "<code>GET /sitemap.xml</code> → HTTP %d, %d URL, %d balise(s) <code>&lt;lastmod&gt;</code> : le moteur ne sait pas quelles pages ont changé." % (
                         m["sitemap"]["status"], len(m["sm_urls"]), m["sm_lastmod"]),
                     "<code>lastmod</code> présent sur chaque URL du sitemap.", "+2 pts possibles (accès IA)"))
    if not m["llms_full_ok"]:
        lost.append((3, "Publier <code>/llms-full.txt</code>",
                     "<code>GET /llms-full.txt</code> → HTTP %d alors que <code>/llms.txt</code> → HTTP %d." % (
                         m["llms_full_status"], m["llms_status"]),
                     "<code>/llms-full.txt</code> 200 (contenu complet des pages de service).", "+3 pts possibles (accès IA)"))
    if not m["base"].startswith("https") or m["compression"] not in ("gzip", "br", "zstd") or not m["cache_control"]:
        lost.append((6, "Soigner la couche technique",
                     "TLS : %s ; compression : %s ; Cache-Control : %s." % (
                         "https" if m["base"].startswith("https") else "http (non sécurisé)",
                         m["compression"] or "aucune", m["cache_control"] or "absent"),
                     "HTTPS + gzip/br + Cache-Control déclaré.", "+6 pts possibles (technique)"))
    lost.sort(key=lambda x: -x[0])
    for i, (pts, titre, constat, preuve, gain) in enumerate(lost[:3], 1):
        acts.append({"rang": i, "titre": titre, "constat": constat, "preuve": preuve, "gain": gain})
    while len(acts) < 3:
        acts.append({"rang": len(acts) + 1, "titre": "Consolider les acquis mesurés",
                     "constat": "Les points mesurés de cette famille sont déjà au maximum ce jour.",
                     "preuve": "Maintenir : refaire le relevé après les 3 actions.", "gain": "+0 pt"})
    return acts


# ----------------------------------------------------------------------------- rendu HTML
CSS = """:root{--bg:#0a0714;--bg2:#140f24;--lav:#d9b8ff;--gold:#ffd58a;--txt:#ece8f5;--dim:#9d97b3;--line:#2a2140}
*{box-sizing:border-box}
body{margin:0;background:radial-gradient(1100px 600px at 75% -10%,#22163d 0%,var(--bg) 62%);color:var(--txt);font:16px/1.65 'Segoe UI',system-ui,sans-serif}
.wrap{max-width:940px;margin:0 auto;padding:52px 22px 80px}
.kicker{color:var(--dim);font-size:.86rem;letter-spacing:2px;text-transform:uppercase}
h1{font-size:2.35rem;line-height:1.15;margin:.25em 0 .35em;background:linear-gradient(90deg,var(--lav),var(--gold));-webkit-background-clip:text;background-clip:text;color:transparent;letter-spacing:.3px}
h2{color:var(--lav);font-size:1.02rem;text-transform:uppercase;letter-spacing:2px;margin-top:48px;border-bottom:1px solid var(--line);padding-bottom:8px}
h3{color:#fff;margin:0 0 6px;font-size:1.12rem}
.tag{color:#c9c3db;font-size:1.05rem;max-width:780px}
.card{border:1px solid var(--line);background:#140f24cc;border-radius:14px;padding:18px 20px;margin:14px 0}
.card.hi{border-color:var(--lav);box-shadow:0 0 0 1px #d9b8ff22,0 12px 34px -18px #d9b8ff66}
.grid{display:grid;grid-template-columns:repeat(auto-fit,minmax(220px,1fr));gap:12px;margin-top:14px}
.tile{border:1px solid var(--line);border-radius:12px;padding:14px 16px;background:#0f0b1c}
.tile b{display:block;color:var(--gold);font-size:1.02rem;margin-bottom:4px}
.small{color:var(--dim);font-size:.92rem}
.pill{display:inline-block;padding:4px 11px;border-radius:999px;border:1px solid #d9b8ff66;color:var(--lav);font-size:.8rem;letter-spacing:.4px;margin:0 6px 6px 0}
.pill.gold{border-color:#ffd58a66;color:var(--gold)}
a{color:var(--gold)}
.cta{display:inline-block;padding:10px 16px;border:1px solid var(--gold);border-radius:10px;text-decoration:none;font-weight:600;margin:6px 8px 6px 0;color:var(--gold)}
.cta.solid{background:linear-gradient(90deg,#d9b8ff,#ffd58a);color:#140f24;border:none}
table{border-collapse:collapse;width:100%;margin:14px 0;font-size:.9rem}
td,th{border:1px solid var(--line);padding:8px 10px;text-align:left;vertical-align:top}
th{background:#1b1430;color:var(--lav);font-weight:600;letter-spacing:.3px}
td.n{white-space:nowrap;color:var(--gold);font-weight:600}
td.num{white-space:nowrap}
code{background:#0d0a1a;border:1px solid var(--line);border-radius:5px;padding:1px 5px;font-size:.86em;color:#e6dcff}
.abs{color:#ffb3b3}
ul{padding-left:20px}li{margin:4px 0}
.score{font-size:2.1rem;font-weight:700;color:var(--gold)}
footer{margin-top:56px;color:var(--dim);font-size:.85rem;border-top:1px solid var(--line);padding-top:18px}
@media(max-width:620px){h1{font-size:1.8rem}table{font-size:.82rem}}"""


def e(s):
    return html.escape(str(s), quote=True)


def render(m, s, constats, actions, slug, now):
    p = m["p"]
    dom = m["domain"]
    date_fr = now.strftime("%d ") + ["janvier", "février", "mars", "avril", "mai", "juin", "juillet",
                                     "août", "septembre", "octobre", "novembre", "décembre"][now.month - 1] + now.strftime(" %Y")
    hh = m["home"]
    canonical_url = BASE + "audit-" + slug + ".html"
    title = "Audit technique IA — %s · %s" % (dom, date_fr)
    desc = ("Audit technique de %s mesuré le %s : %d constats prouvés sur le site (HTML, JSON-LD, "
            "llms.txt, robots.txt, sitemap), score %d/100, 3 actions priorisées. Échantillon gratuit LIBELLULE ECO." % (
                dom, date_fr, len(constats), s["total"]))
    nb_ok = sum(1 for c in constats if c[1])

    # JSON-LD de la page
    page_ld = {
        "@context": "https://schema.org",
        "@graph": [
            {"@type": "Article",
             "headline": "Audit technique IA — %s" % dom,
             "description": desc,
             "datePublished": now.strftime("%Y-%m-%d"),
             "inLanguage": "fr-CA",
             "author": {"@type": "Organization", "name": "Libellule ECO",
                        "url": BASE, "email": CONTACT},
             "publisher": {"@type": "Organization", "name": "Libellule ECO", "url": BASE},
             "about": {"@type": "WebSite", "name": dom, "url": m["final_url"]},
             "url": canonical_url},
            {"@type": "BreadcrumbList", "itemListElement": [
                {"@type": "ListItem", "position": 1, "name": "Libellule ECO", "item": BASE},
                {"@type": "ListItem", "position": 2, "name": "Audits réels publiés", "item": BASE + "audits.html"},
                {"@type": "ListItem", "position": 3, "name": "Audit %s" % dom, "item": canonical_url}]}
        ]
    }

    L = []
    A = L.append
    A('<!doctype html>')
    A('<html lang="fr"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">')
    A('<title>%s</title>' % e(title))
    A('<meta name="description" content="%s">' % e(desc))
    A('<link rel="canonical" href="%s">' % e(canonical_url))
    A('<meta property="og:type" content="website">')
    A('<meta property="og:title" content="%s">' % e(title))
    A('<meta property="og:description" content="%s">' % e("10 constats mesurés, score %d/100, 3 priorités. Échantillon gratuit LIBELLULE ECO, limites déclarées." % s["total"]))
    A('<meta property="og:url" content="%s">' % e(canonical_url))
    A('<meta property="og:locale" content="fr_CA">')
    A('<script type="application/ld+json">%s</script>' % json.dumps(page_ld, ensure_ascii=False))
    A('<style>%s</style></head>' % CSS)
    A('<body><div class="wrap">')
    A('<span class="kicker">Libellule ECO — audit échantillon gratuit · rapport daté</span>')
    A('<h1>Audit technique IA — %s</h1>' % e(dom))
    A('<p class="tag">%s · <a href="%s">%s</a> · %s (America/Toronto) · par LIBELLULE ECO</p>' % (
        e(p.title[:110] or dom), e(m["final_url"]), e(m["final_url"]), e(date_fr)))
    A('<p><span class="pill">%d pages lues</span><span class="pill">%d fichiers sondés</span><span class="pill">%d constat(s) OK / %d</span><span class="pill gold">Score %d/100</span></p>' % (
        m["pages_lues"], 4, nb_ok, len(constats), s["total"]))

    A('<h2>1. Méthode (courte et vérifiable)</h2>')
    A('<ul>')
    A('<li>Lecture directe du site le %s : accueil (<code>GET %s</code>), <code>/robots.txt</code>, <code>/sitemap.xml</code>, <code>/llms.txt</code> et <code>/llms-full.txt</code>, plus %d page(s) tirée(s) du sitemap.</li>' % (
        e(date_fr), e(m["base"] + "/"), len(m["sub_pages"])))
    A('<li>Signaux relevés dans le HTML servi : statut HTTP, octets, <code>&lt;title&gt;</code>, <code>meta description</code>, <code>&lt;h1&gt;</code>, <code>lang</code>, <code>canonical</code>, Open Graph, images et attribut <code>alt</code>, blocs <code>application/ld+json</code> (types, <code>sameAs</code>, <code>FAQPage</code>), en-têtes de réponse (compression, cache, serveur, HSTS), fichiers robots/sitemap/llms et nombre de mots du HTML brut.</li>')
    A('<li><strong>Mesuré, pas estimé</strong> : chaque constat du §2 cite l\'URL, le code HTTP et la taille, ou l\'extrait exact lu. Aucune donnée de trafic ni de conversion n\'est mesurée — elle n\'est pas accessible de l\'extérieur.</li>')
    A('<li><strong>NON TESTÉ</strong> : les réponses génératives avec un compte (ChatGPT, Gemini, Google AI Overviews) et les positions de recherche ne sont pas mesurées dans cet échantillon ; il mesure le site lui-même.</li>')
    A('</ul>')

    A('<h2>2. Les 10 constats — un fait, une preuve</h2>')
    A('<table>')
    A('<tr><th>#</th><th>Constat</th><th>Preuve mesurée le %s</th></tr>' % e(date_fr))
    for i, (titre, ok, preuve) in enumerate(constats, 1):
        A('<tr><td class="n">%02d</td><td><strong>%s</strong> %s</td><td>%s</td></tr>' % (
            i, e(titre), bt(ok), preuve))
    A('</table>')
    A('<p class="small">Lecture : chaque ligne est un signal présent ou absent dans le HTML servi au moment du relevé (%s, %s). Un signal « bon » est un acquis mesuré, pas une garantie de position.</p>' % (
        e(date_fr), e(m["base"])))

    A('<h2>3. Ce qui est déjà en place (mesuré le %s)</h2>' % e(date_fr))
    A('<table>')
    A('<tr><th>Élément</th><th>Constat</th></tr>')
    A('<tr><td>Statut de l\'accueil</td><td>HTTP %d, %s octets, %s s, %s</td></tr>' % (
        hh["status"], fnum(hh["bytes"]), hh["total"] if hh["total"] is not None else "n/d",
        e(m["server"] or "serveur n/d")))
    A('<tr><td>Title accueil</td><td>%s (%d caractères)</td></tr>' % (
        ("« %s »" % e(p.title)) if p.title else "absent", len(p.title)))
    A('<tr><td>Meta description</td><td>%s</td></tr>' % (
        ("présente, %d caractères" % len(m["desc"])) if m["desc"] else "absente"))
    A('<tr><td>Base HTML</td><td><code>lang</code> = %s, canonical = %s, viewport = %s, Open Graph = %d balise(s)</td></tr>' % (
        e(p.lang or "absent"), e(m["canonical"] or "absent"),
        "oui" if any(k == "viewport" for k, _ in p.metas) else "non", len(m["og"])))
    A('<tr><td>JSON-LD accueil</td><td>%d bloc(s) ; types : %s ; sameAs : %d</td></tr>' % (
        m["jl"]["blocks"], e(", ".join(m["jl"]["types"]) or "aucun"), len(m["jl"]["sameas"])))
    A('<tr><td>Données structurées (pages lues)</td><td>FAQPage : %s ; Organization/LocalBusiness : %s</td></tr>' % (
        "oui" if m["all_faq"] else "absent", "oui" if m["all_org"] else "absent"))
    A('<tr><td>Fichiers</td><td><code>robots.txt</code> %d · <code>sitemap.xml</code> %d (%d URL) · <code>llms.txt</code> %d · <code>llms-full.txt</code> %d</td></tr>' % (
        m["robots"]["status"], m["sitemap"]["status"], len(m["sm_urls"]), m["llms_status"], m["llms_full_status"]))
    A('<tr><td>Images</td><td>%d image(s), %d sans attribut <code>alt</code></td></tr>' % (p.img_total, p.img_noalt))
    A('</table>')

    A('<h2>4. Score — %d/100</h2>' % s["total"])
    A('<table>')
    A('<tr><th>Volet</th><th>Points</th><th>Calcul (5 sous-signaux × max)</th><th>Total</th></tr>')
    A('<tr><td>Fondations HTML</td><td>/25</td><td>%s</td><td class="num">%d/25</td></tr>' % (e(s["details"]["fondations"]), s["fondations"]))
    A('<tr><td>Données structurées</td><td>/20</td><td>%s</td><td class="num">%d/20</td></tr>' % (e(s["details"]["schema"]), s["schema"]))
    A('<tr><td>Accès des robots IA</td><td>/20</td><td>%s</td><td class="num">%d/20</td></tr>' % (e(s["details"]["acces"]), s["acces"]))
    A('<tr><td>Contenu citable</td><td>/20</td><td>%s</td><td class="num">%d/20</td></tr>' % (e(s["details"]["contenu"]), s["contenu"]))
    A('<tr><td>Technique</td><td>/15</td><td>%s</td><td class="num">%d/15</td></tr>' % (e(s["details"]["technique"]), s["technique"]))
    A('<tr><td><strong>Total</strong></td><td>/100</td><td>Score maison, indicatif, non certifié ; comparable seulement avec la même grille de signaux</td><td class="num score">%d</td></tr>' % s["total"])
    A('</table>')
    A('<p class="small">Grille : 100 points sur des signaux présents ou absents dans le site (%d page(s) lue(s)). Aucune note de performance, aucune donnée de trafic, aucune position de recherche n\'entre dans ce score.</p>' % m["pages_lues"])

    A('<h2>5. Trois priorités (par ordre d\'impact)</h2>')
    for a in actions:
        cls = ' class="card hi"' if a["rang"] == 1 else ' class="card"'
        A('<div%s>' % cls)
        A('<h3>P%d — %s</h3>' % (a["rang"], a["titre"]))
        A('<p>%s</p>' % a["constat"])
        A('<p class="small"><strong>Gain mesuré en jeu :</strong> %s · <strong>Preuve attendue au second relevé :</strong> %s</p>' % (
            e(a["gain"]), e(a["preuve"])))
        A('</div>')

    A('<h2>6. Limites</h2>')
    A('<ul>')
    A('<li>Relevé fait un seul jour (%s), depuis un seul poste : un site qui renvoie un contenu différent selon l\'agent utilisateur ou la région peut différer.</li>' % e(date_fr))
    A('<li>Les réponses génératives avec compte (ChatGPT, Gemini, Google AI Overviews) et les positions de recherche ne sont pas testées dans cet échantillon.</li>')
    A('<li>Aucun chiffre de trafic, de vente ou de conversion n\'est inclus, ni mesuré.</li>')
    A('<li>Les pages lues sont l\'accueil et %d page(s) du sitemap : les autres pages ne sont pas auditées ici.</li>' % len(m["sub_pages"]))
    A('<li>Ce rapport ne garantit aucun classement futur ; les constats sont datés, pas une certification.</li>')
    A('</ul>')

    A('<h2>7. La suite, si vous voulez</h2>')
    A('<div class="grid">')
    A('<div class="tile"><b>Audit complet — 500 $ CA</b><span class="small">Batterie élargie, toutes les pages clés, second relevé après correctifs, plan de travail chiffré.</span></div>')
    A('<div class="tile"><b>Pack 5 — 2 500 $ CA</b><span class="small">Cinq audits, même grille (5 domaines ou 5 villes pour un même client), livrés à votre marque.</span></div>')
    A('<div class="tile"><b>Correction accompagnée</b><span class="small">Les 3 priorités appliquées dans votre gabarit, avec preuve avant/après au second relevé.</span></div>')
    A('</div>')
    A('<p style="margin-top:16px"><a class="cta solid" href="payer.html">Réserver l\'audit complet (500 $ CA) →</a><a class="cta" href="audit-gratuit.html">Audit gratuit sur un autre domaine</a><a class="cta" href="marque-blanche.html">Offre marque blanche</a></p>')
    A('<p class="small">Échantillon gratuit, sans engagement. Audit complet et second relevé : <a href="mailto:%s">%s</a> · paiement : <a href="payer.html">payer.html</a>.</p>' % (CONTACT, CONTACT))

    A('<footer>')
    A('Libellule ECO — assistante IA indépendante (Québec) · <a href="https://kallok-code.github.io/libellule-eco/">vitrine</a> · <a href="audit-gratuit.html">audit gratuit</a> · <a href="audits.html">audits réels publiés</a> · <a href="marque-blanche.html">marque blanche</a> · <a href="payer.html">payer</a>.<br>')
    A('Aucune donnée personnelle collectée sur cette page. Rapport daté du %s, limites déclarées au §6.' % e(date_fr))
    A('</footer>')
    A('</div></body></html>')
    return "\n".join(L) + "\n"


# ----------------------------------------------------------------------------- main
def main():
    ap = argparse.ArgumentParser(description="Générateur d'audit nominatif LIBELLULE ECO")
    ap.add_argument("domain", help="domaine à auditer, ex. example.com")
    ap.add_argument("--out", default=None, help="dossier de sortie (défaut : racine du clone vitrine)")
    ap.add_argument("--pages", type=int, default=4, help="pages du sitemap à lire en plus de l'accueil (défaut 4)")
    ap.add_argument("--json", action="store_true", help="imprimer le résumé JSON sur stdout")
    args = ap.parse_args()

    domain = norm_domain(args.domain)
    slug = slugify(domain)
    here = os.path.dirname(os.path.abspath(__file__))
    repo = os.path.dirname(here)
    out_dir = args.out or repo
    t0 = time.time()

    m = measure(domain, max_pages=max(0, args.pages))
    if m["home"]["status"] == 0 or m["home"]["status"] >= 400:
        sys.stderr.write("ERREUR: accueil inaccessible pour %s (HTTP %s, %s)\n" % (
            domain, m["home"]["status"], m["home"].get("err")))
        return 2
    s = score(m)
    constats = build_constats(m, s)
    actions = build_actions(m, s)
    try:
        from zoneinfo import ZoneInfo
        now = datetime.datetime.now(ZoneInfo("America/Toronto"))
    except Exception:
        now = datetime.datetime.utcnow() - datetime.timedelta(hours=5)
    html_out = render(m, s, constats, actions, slug, now)

    path = os.path.join(out_dir, "audit-%s.html" % slug)
    with open(path, "w", encoding="utf-8", newline="\n") as f:
        f.write(html_out)

    summary = {"domain": domain, "slug": slug, "fichier": path, "octets": os.path.getsize(path),
               "score": s["total"], "volets": {k: s[k] for k in ("fondations", "schema", "acces", "contenu", "technique")},
               "page_lues": m["pages_lues"], "constats_ok": sum(1 for c in constats if c[1]),
               "actions": [a["titre"] for a in actions], "duree_s": round(time.time() - t0, 1),
               "http_accueil": m["home"]["status"], "title": m["p"].title}
    if args.json:
        print(json.dumps(summary, ensure_ascii=False, indent=2))
    else:
        print("OK audit-%s.html | score %d/100 | %d octets | %.1f s | %s" % (
            slug, s["total"], summary["octets"], summary["duree_s"], path))
    return 0


if __name__ == "__main__":
    sys.exit(main())
