#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Controlli sul sito generato — innesto dalla versione di Codex.

Servono a rendere verificabili le cose che altrimenti sono promesse: la parità
fra le due lingue, i link che risolvono, e le regole della ricerca che non si
vedono guardando la pagina (lessico on-chain, prezzi, date che invecchiano).

Uso:  python3 _build/test.py
Esce con codice 1 se un controllo fallisce, così si può incatenare al build.
"""

import os, re, sys
import xml.etree.ElementTree as ET

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SKIP = ("_source", "_build")

fails, checks = [], 0

def check(cond, msg):
    global checks
    checks += 1
    if not cond:
        fails.append(msg)

def pages():
    for d, _, fs in os.walk(ROOT):
        if any(s in d for s in SKIP):
            continue
        for f in sorted(fs):
            if f.endswith(".html"):
                p = os.path.join(d, f)
                yield os.path.relpath(p, ROOT).replace(os.sep, "/"), p

ALL = dict(pages())

# Gli anni che una pagina può mostrare fuori dalle proiezioni: quelli delle opere,
# letti dal testo di build.py (WORKS, campo "year"), più il 1968 della bio. L'anno di
# un'opera lo decide Paolo, e sta nella sua scheda: il test non lo deduce, lo legge.
# Fino al 1 dic 2026 gli anni ammessi erano scritti a mano, «2026» e «1968»; ora,
# quando Paolo dà a un'opera un anno diverso dal 2026, il test lo accetta senza
# correzioni (prompt audit del 1 dic 2026; Paolo: «gli anni delle opere li decido io»).
# Si legge il testo, non si importa il modulo, che costruirebbe.
with open(os.path.join(os.path.dirname(os.path.abspath(__file__)), "build.py"), encoding="utf-8") as _f:
    _BUILD = _f.read()
ANNI_AMMESSI = set(re.findall(r'"year":\s*"(\d{4})"', _BUILD)) | {"1968"}
EN = {k: v for k, v in ALL.items() if not k.startswith("it/")}
IT = {k: v for k, v in ALL.items() if k.startswith("it/")}

# ------------------------------------------------------------------ parità

check(len(EN) > 0, "nessuna pagina inglese trovata")
check(len(EN) == len(IT), f"le due lingue non hanno lo stesso numero di pagine: EN {len(EN)}, IT {len(IT)}")
for k in EN:
    check("it/" + k in IT, f"manca la gemella italiana di {k}")
for k in IT:
    check(k[3:] in EN, f"la pagina italiana {k} non ha gemella inglese")

# ------------------------------------------------- link, lingua, intestazione

# Parole inequivocabili: vietate ovunque nel testo visibile.
VIETATE = ["nft", "mint", "minted", "blockchain", "ethereum", "etherscan",
           "token", "not looped", "non-looped"]
# Parole del lessico di mercato che in inglese sono anche parole comuni
# («let it drop»): si controllano solo dove sarebbero identità, cioè nel
# titolo della pagina, nella navigazione e nelle intestazioni.
VIETATE_IN_TESTATE = ["drop", "floor", "listing", "holder"]

for rel, path in ALL.items():
    t = open(path, encoding="utf-8").read()
    d = os.path.dirname(path)
    lang = "it" if rel.startswith("it/") else "en"

    # ogni riferimento locale punta a un file che esiste
    for m in re.findall(r'(?:href|src)="([^"]+)"', t):
        if m.startswith(("http", "mailto:", "#")):
            continue
        target = os.path.normpath(os.path.join(d, m.split("#")[0].split("?")[0]))
        check(os.path.isfile(target), f"{rel}: riferimento rotto → {m}")

    # ogni link di pagina resta nella propria lingua. L'unica uscita ammessa è
    # il cambio lingua: il <link rel="alternate"> e l'ancora nell'intestazione.
    # Senza questo controllo un link che esiste ma porta all'altra lingua passa
    # inosservato: era il caso di tutta la navigazione italiana fino al 3 ago 2026.
    for tag in re.findall(r'<(?:a|link)\b[^>]*href="[^"]+"[^>]*>', t):
        if 'rel="alternate"' in tag or 'language-link' in tag:
            continue
        href = re.search(r'href="([^"]+)"', tag).group(1)
        if href.startswith(("http", "mailto:", "#")) or not href.endswith(".html"):
            continue
        dest = os.path.relpath(os.path.normpath(os.path.join(d, href.split("#")[0])),
                               ROOT).replace(os.sep, "/")
        check(("it" if dest.startswith("it/") else "en") == lang,
              f"{rel}: link fuori lingua ({lang}) → {href}")

    check(f'<html lang="{lang}"' in t, f"{rel}: attributo lang mancante o sbagliato")
    check('rel="alternate"' in t, f"{rel}: manca il link alla gemella nell'altra lingua")
    check('class="site-nav"' in t, f"{rel}: manca la barra di navigazione")
    check('favicon-32.png' in t, f"{rel}: manca il favicon")
    check('<title>' in t and '</title>' in t, f"{rel}: manca il titolo")
    check(re.search(r'<meta name="description" content="[^"]+"', t) is not None,
          f"{rel}: descrizione mancante o vuota")

    # regole della ricerca che non si vedono a occhio
    visible = re.sub(r"<[^>]+>", " ", t).lower()
    for w in VIETATE:
        check(re.search(rf"\b{re.escape(w)}\b", visible) is None,
              f"{rel}: parola vietata nel testo visibile → «{w}»")
    testate = " ".join(x for tup in re.findall(r"<title>(.*?)</title>|<h[1-3][^>]*>(.*?)</h[1-3]>",
                                               t, flags=re.S | re.I) for x in tup)
    testate = re.sub(r"<[^>]+>", " ", testate).lower()
    for w in VIETATE_IN_TESTATE:
        check(re.search(rf"\b{w}\b", testate) is None,
              f"{rel}: lessico di mercato in una posizione identitaria → «{w}»")
    check(re.search(r"[€$]\s?\d", visible) is None, f"{rel}: sembra esserci un prezzo")
    # nessuna data morta: gli anni ammessi sono quelli delle opere, dentro le schede.
    # Le misure in pixel non sono date: "2560 × 1920" contiene un 1920 che non è
    # un anno, e va tolto prima di cercare, altrimenti la targa fa fallire il test.
    # Le proiezioni portano le loro date (Paolo, 18 ott 2026): una selezione del 2026
    # può andare in sala nel 2027, ed è una data dell'ente, non una promessa nostra.
    # Gli anni dentro le voci di proiezione si controllano a parte: mai prima del 2026.
    proiezioni = " ".join(re.findall(r'<div class="screening">(.*?)</div>', t, flags=re.S))
    for y in re.findall(r"\b(19\d\d|20\d\d)\b", re.sub(r"<[^>]+>", " ", proiezioni)):
        check(int(y) >= 2026, f"{rel}: anno di proiezione anteriore alle opere → {y}")
    fuori = re.sub(r'<div class="screening">.*?</div>', " ", t, flags=re.S)
    fuori = re.sub(r"\d{3,4}\s*×\s*\d{3,4}", "", re.sub(r"<[^>]+>", " ", fuori).lower())
    for y in re.findall(r"\b(19\d\d|20\d\d)\b", fuori):
        check(y in ANNI_AMMESSI, f"{rel}: anno inatteso in pagina → {y}")

# ------------------------------------------------------------ struttura viva

home = ALL["index.html"]
t = open(home, encoding="utf-8").read()
check("autoplay" in t, "la Home non parte da sola senza JavaScript")
check("muted" in t, "il video della Home non è muto per attributo")
# Dall'1 ago 2026 la Home non ripete: l'opera finisce e resta sull'ultimo
# fotogramma, come nella pagina opera. Il replay lo decide chi guarda.
check(" loop" not in t, "la Home è tornata in loop: l'opera deve finire e restare sull'ultimo fotogramma")
check("act-i-site.mp4" in t, "la Home non usa il file dell'opera")
check("home-video-toggle" in t, "manca il comando Play/Pausa")

works = open(ALL["works/index.html"], encoding="utf-8").read()
check("<video" not in works, "l'indice Works contiene un video: deve avere solo fermi immagine")
check(works.count("<img") >= 2, "l'indice Works non mostra i fermi immagine")
check("I Don't" in works, "Act III non è dichiarato nell'indice")
# Fino al 6 set 2026 qui si controllava il contrario: che Act III NON portasse una
# data, perché era annunciato e un segnaposto con una data invecchia. Ora l'opera è
# uscita, quindi la riga d'attesa non deve più esistere in nessuna delle due lingue —
# una riga «in produzione» sotto un'opera pubblicata è uno strato fermo.
check("In production" not in works and "In produzione" not in works,
      "l'indice porta ancora la riga d'attesa di Act III")

for slug in ("i-have-to", "i-could", "i-dont"):
    p = ALL.get(f"works/{slug}/index.html")
    check(p is not None, f"manca la pagina opera {slug}")
    if p:
        w = open(p, encoding="utf-8").read()
        # Dall'1 ago 2026 il player è nativo: niente terzi fra l'opera e chi guarda,
        # e la tenuta sull'ultimo fotogramma non dipende dal pannello di nessuno.
        check("player.vimeo.com" not in w, f"{slug}: è tornato un embed di terzi")
        check("<video" in w, f"{slug}: manca il player nativo")
        check("autoplay" not in w, f"{slug}: il player parte da solo, non deve")
        check(" loop" not in w, f"{slug}: il video è in loop, deve finire e restare")
        check("controls" in w, f"{slug}: mancano i controlli, lo spettatore non può avviare")
        check("2560" in w and "3840" in w,
              f"{slug}: la targa non dichiara risoluzione mostrata e originale")

# Dal 12 set 2026 gli Appunti sono chiusi: nessuna pagina di appunto deve
# esistere, e Writing è il saggio stesso (niente più indice a due colonne).
check(not any(k.startswith("writing/silences/") or k.startswith("it/writing/silences/") for k in ALL),
      "esistono ancora pagine di appunti")
check("writing/thought/index.html" not in ALL, "esiste ancora /writing/thought/: Writing è il saggio")
w = open(ALL["writing/index.html"], encoding="utf-8").read()
check('class="toc"' in w and 'id="t1"' in w, "Writing non porta il saggio con le sezioni")

about = open(ALL["about/index.html"], encoding="utf-8").read()
check("1968" in about, "About non porta il blocco fattuale")
check("paolo-ricaldone.jpg" in about, "About non porta il ritratto")

check('class="screening"' not in about, "le proiezioni stanno ancora in About: hanno la loro pagina")
scr = open(ALL["screenings/index.html"], encoding="utf-8").read()
check(scr.count('class="screening"') >= 1, "Screenings non porta le proiezioni")

contact = open(ALL["contact/index.html"], encoding="utf-8").read()
check("mailto:" in contact, "Contact non ha l'email cliccabile")
check(sum("mailto:" in open(p, encoding='utf-8').read() for p in ALL.values()) == 2,
      "l'email compare fuori da Contact: deve stare solo lì (una volta per lingua)")

# Sitemap e robots.txt (23 dic 2026): una voce per pagina generata e nessuna in più, ogni
# voce con le due gemelle, e robots.txt che la indica. Gli indirizzi sono quelli serviti,
# la cartella senza index.html. Il dominio si legge da build.py, come gli anni.
SITE = re.search(r"^SITE = '([^']+)'", _BUILD, flags=re.M).group(1)

def indirizzo(rel):
    return f"{SITE}/{rel[:-len('index.html')]}"

_sm = os.path.join(ROOT, "sitemap.xml")
check(os.path.isfile(_sm), "manca sitemap.xml")
sm = open(_sm, encoding="utf-8").read() if os.path.isfile(_sm) else ""
try:
    ET.fromstring(sm)
    _xml = True
except ET.ParseError:
    _xml = False
check(_xml, "sitemap.xml non è XML valido")
locs = re.findall(r"<loc>([^<]+)</loc>", sm)
check(sorted(locs) == sorted(indirizzo(k) for k in ALL),
      "la sitemap non elenca esattamente le pagine generate")
for blocco in re.findall(r"<url>(.*?)</url>", sm, flags=re.S):
    loc = re.search(r"<loc>([^<]+)</loc>", blocco).group(1)
    alt = dict(re.findall(r'hreflang="(en|it)" href="([^"]+)"', blocco))
    check(set(alt) == {"en", "it"} and loc in alt.values() and all(a in locs for a in alt.values()),
          f"sitemap: gemelle mancanti o rotte per {loc}")
_rb = os.path.join(ROOT, "robots.txt")
check(os.path.isfile(_rb) and f"Sitemap: {SITE}/sitemap.xml" in open(_rb, encoding="utf-8").read(),
      "robots.txt non indica la sitemap")

# Laurel delle proiezioni (23 dic 2026): in WebP, leggeri e tutti usati. Un PNG alto 300 px
# pesava fino a 74 KB, lo stesso laurel in WebP quasi senza perdita sta sotto i 30: il tetto
# a 40 KB ferma un file entrato senza conversione. Il comando sta in build.py, sopra
# SCREENING_LAURELS.
_ld = os.path.join(ROOT, "assets", "screenings")
for f in sorted(x for x in os.listdir(_ld) if not x.startswith(".")):
    check(f.endswith(".webp"), f"assets/screenings/{f}: il laurel non è in WebP")
    check(os.path.getsize(os.path.join(_ld, f)) <= 40 * 1024,
          f"assets/screenings/{f}: pesa più di 40 KB, va convertito")
    check(f in scr, f"assets/screenings/{f}: file che nessuna riga di Screenings usa")

# Documenti di lavoro (23 dic 2026): un .md che sta nel repo fuori da _build/ e _source/
# viene servito a chi ne conosce l'indirizzo, quindi ognuno deve avere la sua regola 404
# forzata in _redirects. E la copia in radice, quella che Netlify legge, deve essere
# uguale alla fonte in _build/.
red = open(os.path.join(ROOT, "_redirects"), encoding="utf-8").read()
check(red == open(os.path.join(ROOT, "_build", "_redirects"), encoding="utf-8").read(),
      "_redirects in radice è diverso dalla fonte in _build/")
for d, dirs, fs in os.walk(ROOT):
    dirs[:] = [x for x in dirs if not x.startswith(".") and x not in SKIP]
    for f in sorted(fs):
        if f.endswith(".md"):
            rel = "/" + os.path.relpath(os.path.join(d, f), ROOT).replace(os.sep, "/")
            check(re.search(rf"^{re.escape(rel)}\s+/404\s+404!\s*$", red, flags=re.M) is not None,
                  f"{rel}: documento di lavoro servito dal sito, manca la regola 404 in _redirects")

# ----------------------------------------------------------------- esito

print(f"{checks} controlli su {len(ALL)} pagine")
if fails:
    print(f"\n{len(fails)} falliti:")
    for f in fails:
        print("  ✗", f)
    sys.exit(1)
print("tutto a posto")
