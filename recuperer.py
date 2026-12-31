#!/usr/bin/env python3
"""Programme sport des chaînes Telenet (Flandre) : Play Sports, DAZN, Eurosport et chaînes générales.

  - guide      : guide TV public de Telenet. Donne les numéros, les heures, les équipes et le direct.
  - calendrier : calendrier Play Sports, pour confirmer les directs de la semaine en cours
  - journal    : directs du jour annoncés par la DH / Les Sports+
Écrit programme.js, que index.html affiche. Aucune dépendance : Python 3.9 ou plus récent suffit.
"""
import html as html_lib
import json
import re
import sys
import time
import urllib.request
from collections import Counter
from datetime import date, datetime, timedelta, timezone
from html.parser import HTMLParser
from pathlib import Path
from zoneinfo import ZoneInfo

URL_CHAINES = ("https://spark-prod-be.gnp.cloud.telenet.tv/eng/web/linear-service/v2/channels"
               "?cityId=28001&language=nl&productClass=Orion-DASH")     # numérotation de la Flandre
URL_GUIDE = "https://staticqbr-prod-be.gnp.cloud.telenet.tv/eng/web/epg-service-lite/be/nl/events/segments/"
URL_CALENDRIER = ("https://www2.telenet.be/residential/nl/producten/telenet-tv/"
                  "play-sports/sportkalender.html")
# Numéros de Bruxelles et de Wallonie (les mêmes) : liste officielle Telenet « TV box », novembre 2026.
# https://www2.telenet.be/content/dam/www-telenet-touch/nl/klantenservice/tv-en-entertainment/zenderkaarten/november-2026/Zendernummers-TVbox-nov26-FR.pdf
# None = absente de cette liste. « fr » à la fin = version française quand les deux existent.
BRUXELLES_WALLONIE = {
    "rtbf la une": 1, "rtbf tipik": 2, "rtl tvi": 3, "rtl club": 4, "rtl plug": 5, "tf1": 6, "rtbf la trois": 7,
    "ab3": 8, "abx": 9, "r. contact vision": 12, "tv5monde": 15, "ln24": 16, "cstar": 17, "nickelodeon fr": 20,
    "nick jr fr": 21, "baby tv": 23, "france 2": 25, "france 3": 26, "france 4": 27, "france 5": 28,
    "rtl district": 29, "arte belgique": 30, "tmc": 32, "tfx": 33, "tv breizh": 45, "nat geo fr": 46, "discovery fr": 47,
    "vtm": 100, "vrt 1": 101, "play": 102, "vrt canvas": 103, "vtm 2": 104, "play fictie": 105, "vtm 3": 106,
    "trends z": 108, "vtm 4": 109, "play actie": 110, "nat geo": 111, "ketnet": 112, "discovery": 113,
    "star channel": 114, "njam!": 115, "plattelandstv": 116, "vtm gold": 117, "disney": 119, "bbc belgium": 120,
    "nickelodeon": 121, "nick jr.": 122, "nickelodeon ukraine": 123, "disney junior": 124, "studio 100 tv": 125,
    "play crime": 126, "ment55": 127, "mentpop": 128, "q-music": 129, "play kerst": 130, "mtv": 131, "tlc": 132,
    "hgtv": 133, "comedy central": 134, "stingray classica": 135, "eclips tv": 136, "history.tv": 138,
    "cartoon network": 141, "vlaams parlement 24/7": 142, "id": 143, "dobbit tv": 145, "out tv": 146,
    "2m monde": 201, "al maghreb tv": 202, "trt": 203, "rai uno": 210, "mediaset italia": 213, "tve": 214,
    "israel+": 217, "bbc 1": 220, "bbc 2": 221, "npo 1": 230, "npo 2": 231, "npo 3": 232, "ard": 240, "zdf": 241,
    "rtl tele": 245, "vox": 246, "n-tv": 247, "lci": 300, "euronews": 301, "france 24": 302, "cnn": 303,
    "cnbc europe": 304, "bbc news": 305, "al jazeera eng.": 306, "cgtn": 311, "bloomberg": 312,
    "play more cinema": 320, "play more kicks": 322, "play more black": 325, "shortstv": 334, "animal planet": 344,
    "crime + investigation": 350, "disc id": 351, "disc science": 352, "e! ent": 353, "nat geo wild": 355,
    "cartoonito": 361, "mezzo live": 374, "voo sport world 1": 380, "voo sport world 2": 381, "voo sport world 3": 382,
    "be 1": 400, "be ciné": 401, "be séries": 402, "be 1+1h": 405, "play sports 1 fr": 415, "play sports 2 fr": 416,
    "play sports 1": 610, "play sports 2": 611, "play sports 3": 612, "play sports 4": 613, "play sports 5": 614,
    "play sports golf": 615, "play sports 6": 616, "play sports 7": 617, "horse & country": 619, "eurosport fr": 620,
    "eurosport": 621, "eurosport 2": 622, "sport 10": 623, "w sport": 624,
    "dazn pro league 1": 720, "dazn pro league 2": 721, "dazn 1": 725, "dazn 2": 726,
    "dazn pro league 1 fr": None, "dazn pro league 2 fr": None, "dazn 1 fr": None, "dazn 2 fr": None}
JOURS = 8
SORTIE = Path(__file__).resolve().parent / "programme.js"
PREFIXE = "window.PROGRAMME = "
BRUXELLES = ZoneInfo("Europe/Brussels")

PREMIUM = re.compile(r"^(play sports|dazn)", re.I)      # le guide y signale toujours le direct
AUTRES_SPORT = re.compile(r"voo ?sport|eurosport|sport 10|\bw[- ]?sport|motorvision|motor vision|automoto|horse", re.I)
VIDES = re.compile(r"^(play sports( open| dagpas)?|geen uitzending|fin des programmes|einde uitzending|programma.s .*|(eurosport )?(nieuws|news)|the minute|teleshopping)$", re.I)
EMISSION_SPORT = re.compile(r"\bsporza\b|studio sport|\bnos sport\b|\bsportschau\b|match of the day|final score", re.I)
SANS_INTERET = re.compile(r"^(aflevering|épisode|episode|folge)\s*\d+$", re.I)
# Le premier motif trouvé gagne : du plus précis au plus général.
SPORTS = [(re.compile(m, re.I), s) for m, s in [
    (r"american ?football|football ?am[ée]rican|football ?am[ée]ricain|\bnfl\b", "American football"),
    (r"veldrij|cyclo-?\s?cross|superprestige|x[²2]o badkamers", "Veldrijden"),
    (r"zaalvoetbal|futsal", "Zaalvoetbal"),
    (r"mountain ?bik|\bvtt\b|\bbmx\b", "Mountainbike"),
    (r"basket|euro ?league|eurocup|\bnba\b|\bbnxt\b", "Basketbal"),
    (r"beach.?voll|volley", "Volleybal"),
    (r"handbal", "Handbal"),
    (r"ice ?hockey|ijshockey|hockey sur glace|\bnhl\b", "IJshockey"),
    (r"hockey", "Hockey"),
    (r"padel", "Padel"),
    (r"table ?tennis|tafeltennis|tennis de table", "Tafeltennis"),
    (r"tennis|\batp\b|\bwta\b|roland.garros|wimbledon", "Tennis"),
    (r"darts|fl[ée]chettes", "Darts"),
    (r"snooker|billiard|biljart|\bpool\b", "Snooker"),
    (r"formul[ea] ?[1e]|\bf1\b|motor|\bmoto|\brally|\bdtm\b|nascar|indycar|\betcr\b|extreme e\b|endurance|sprint cup|inside line|\bwec\b|\bcar racing|autosport|racing cars|karting|automobil|sports? m[ée]cani|superbike", "Autosport"),
    (r"biathlon|biatlon|\bski|alpineski|schanzen|nordic|skiing|skiën|langlauf|snowboard|schansspring|bobsle|\bluge|skeleton|schaats|short ?track|skating|patinage|bobsleigh|sports? d.hiver|curling|winter ?sport|wintersports", "Wintersport"),
    (r"golf|\bpga\b|dp world|\blpga\b", "Golf"),
    (r"rugby", "Rugby"),
    (r"box(ing|en|e)\b|boks|\bmma\b|\bufc\b|kickbox|wrestl|worstel|judo|karate|martial|\bglory\b", "Vechtsport"),
    (r"horse|equestr|paarden|jumping|ruitersport|hippi|[ée]quitation|jumping", "Paardensport"),
    (r"athleti[ck]s|atletiek|athl[ée]tisme|cross-country|marathon|running|trail run|golden trail|walking", "Atletiek"),
    (r"swim|zwem|natation|voile|aviron|water ?sport|sailing|zeil|surf|rowing|roeien|diving", "Watersport"),
    (r"baseball|\bmlb\b|honkbal", "Honkbal"),
    (r"cricket", "Cricket"),
    (r"triath?lon", "Triatlon"),
    (r"gymnast|gymnique|turnen", "Turnen"),
    (r"cycling|wielren|cyclisme|\bronde van\b|\btour de\b", "Wielrennen"),
    (r"soccer|football|voetbal|premier league|bundesliga|la ?liga|serie a\b|ligue 1|pro league|challenger pro|croky cup|"
     r"eredivisie|\bknvb\b|champions league|europa league|conference league|youth league|super ?cup|supercoppa|"
     r"\bfa cup\b|carabao|coppa italia|copa del rey|lotto super league|nations league|super league|\bwsl\b|\bfifa\b|\buefa\b|\bjpl\b", "Voetbal"),
]]


# ----------------------------------------------------------------- Outils
def telecharger(url):
    for essai in range(3):
        try:
            requete = urllib.request.Request(url, headers={
                "User-Agent": "Mozilla/5.0 (programme sport pour agences)", "Accept-Language": "nl-BE,nl;q=0.9"})
            with urllib.request.urlopen(requete, timeout=60) as reponse:
                return reponse.read().decode("utf-8", "replace")
        except OSError:
            if essai == 2:
                raise
            time.sleep(2 + 3 * essai)


def propre(texte):
    texte = html_lib.unescape(texte or "").replace("\u00a0", " ")
    return re.sub(r"\s+", " ", texte).strip()


def trouver_sport(*textes):
    for texte in textes:
        for motif, sport in SPORTS:
            if texte and motif.search(texte):
                return sport
    return None


# ------------------------------------------- Tri : match ou événement, ou émission
SPORTS_EQUIPES = {"Voetbal", "Basketbal", "American football", "IJshockey", "Handbal", "Rugby", "Hockey", "Zaalvoetbal", "Volleybal"}
AFFICHE = re.compile(r"\S\s+[-–]\s+\S")      # « Équipe A - Équipe B »
SANS_PROGRAMME = re.compile(r"^(play sports( open| dagpas)?|geen uitzending|einde uitzending|fin des programmes|wordt aangekondigd|programma.s .*|programme [àa] (venir|communiquer)|"
                            r"[àa] bient[ôo]t sur.*|teleshopping|t[ée]l[ée]-?achat|nieuws|news|the minute)$|bient[ôo]t sur voo", re.I)
# Émissions où l'on discute, magazines et documentaires. Pour en retirer une autre, ajouter son nom ici.
PLATEAU = re.compile(
    r"\binside\b|gameday|nfl extra|ongefilterd|(sans|non) filtre|road ?trip|making of|\bshow\b|ballroom|chalet club|"
    r"\bmagazine\b|\bpodcast\b|\bpreview\b|voorbeschouwing|nabeschouwing|persconferentie|conf[ée]rence de presse|\bfiles\b|\bstories\b|"
    r"motorstories|gearing up|the contenders|jockey fit|faultless|wereld van luiten|world of luiten|anatomy of|serving sunshine|"
    r"match that changed|\btg sport\b|t[ée]l[ée]foot|stade 2|100 ?% sport|sport ?week-?end|final score|match of the day|"
    r"r[ée]tro sport|david goffin|fish my city|alors on bouge|iedereen beweegt|nederland in beweging|elfstedentocht 1997|"
    r"yoga|fitness|sport [àa] la maison|aerobic|pilates|documentaire|documentary|inside line|fastzone|megan.s (the )?ride|meg and simon|dream big|mustangs. corral|racehorse week|equus worldwide|fox-pitt|being sven|fighting for freedom|secrets of|extreme iceland|martial arts$|teledeporte|expressports|sportclub|midmid|domenica sportiva|hall of fame|empire of winds|a simple path|beyond the boundary|mtb heroes|modern day gladiators|roads end|running the world|story of masters|ultimate goal|sportjournaal|image du jour|luxus and|fascination mercedes|mobility of tomorrow|el presidente|allez l.union|^being |laatste duel|post-season|backstage pass|eleven retro|(œ|oe)il des pros|film officiel|official film|andere tijden|studio sport$", re.I)
RESUMES = re.compile(r"samenvatting|jaaroverzicht|highlights?\b|hoogtepunten|\bbest (of|moments|plays|dunks)\b|top plays|wrapped|^matchdag$|weekly|\breview\b|\bh/l\b|"
                     r"(meilleurs|grands|beaux) moments|temps forts|\br[ée]sum[ée]s?\b|r[ée]trospective", re.I)
GENRES_PLATEAU = re.compile(r"magazine|documentary|\btalk|news|fitness", re.I)


def raison_retrait(titre, detail, sport, minutes, direct, bouquet, genres="", equipes=False, evenement=False):
    """Pourquoi l'émission n'est pas affichée, ou None si c'est un match ou un événement. En cas de doute : None.
    « ? » à la fin : à retirer seulement si aucune source ne l'annonce en direct."""
    court = detail if len(detail) < 70 and not direct else ""
    match = equipes or bool(AFFICHE.search(titre) and sport in SPORTS_EQUIPES)
    if SANS_PROGRAMME.search(titre):
        return "pas de programme"
    if RESUMES.search(titre):
        return "résumé"
    if RESUMES.search(court):
        return "résumé ?"
    if PLATEAU.search(titre) or (not match and PLATEAU.search(court)):
        return "émission"
    if match:
        return "résumé" if minutes < 35 and not direct and sport in SPORTS_EQUIPES else None
    if direct:
        return "remplissage" if bouquet and minutes < (40 if evenement else 60) else None
    if GENRES_PLATEAU.search(genres):
        return "émission ?"
    return "remplissage" if bouquet and minutes < 40 else None


# ------------------------------------------------ Étiquettes : LIVE, rediffusion
ECART = 15 * 60000      # différence d'heure acceptée entre deux guides


def cle_chaine(nom):
    n = re.sub(r"^rtbf\s|\s(tv|belgique)$", "", nom.lower())
    n = re.sub(r"[^a-z0-9+]", "", n)
    return {"eurosport": "eurosport1", "bbcone": "bbc1", "bbctwo": "bbc2", "voosportworld1": "voosport1", "voosportworld2": "voosport2"}.get(n, n)


def index_directs(emissions):
    """[(chaîne, langue, début, fin, sport, direct)] -> {chaîne: {langue: [...]}}, seulement si le guide y signale des directs."""
    index = {}
    for nom, langue, s, e, sport, direct in emissions:
        index.setdefault(cle_chaine(nom), {}).setdefault(langue, []).append((s, e, sport, direct))
    return {c: lots for c, lots in index.items() if any(lot[i][3] for lot in lots.values() for i in range(len(lot)))}


def voisins(index, z, x):
    """Ce que l'autre guide dit de la même chaîne à la même heure : liste de vrai (direct) ou faux."""
    lots = index.get(cle_chaine(z["n"]), {})
    exact = z["l"] in lots      # sinon, autre version (FR ou NL) : il faut au moins que ce soit le même sport
    trouves = []
    for s, e, sport, direct in lots[z["l"]] if exact else [v for lot in lots.values() for v in lot]:
        commun = min(e, x["e"]) - max(s, x["s"])
        # La même émission : début proche et au moins la moitié de la plus courte en commun.
        if abs(s - x["s"]) <= ECART and commun >= 0.5 * min(e - s, x["e"] - x["s"]) and (exact or sport == x["sport"]):
            trouves.append(direct)
    return trouves


def noter_retrait(retires, x, raison, chaine):
    """Compte l'émission retirée. Vrai si elle est retirée tout de suite, faux s'il faut d'abord vérifier le direct."""
    cle = f"{raison.rstrip(' ?')} | {chaine['n']} | {x['t']}"
    if raison.endswith("?"):
        x["retrait"] = cle
        return False
    retires[cle] += 1
    return True


def ecarter(lignes, retires):
    """Après la vérification du direct : retire les magazines et résumés que personne n'annonce en direct."""
    gardees = []
    for x in lignes:
        cle = x.pop("retrait", None)
        if cle and not x["live"]:
            retires[cle] += len(x["z"])
        else:
            gardees.append(x)
    return gardees


# Longues émissions qui enchaînent plusieurs sports : le guide ne peut pas dire si tout est en direct.
LONGUES = re.compile(r"sportschau|sportstudio|studio sport live", re.I)


def longue_emission(x):
    """Sur une chaîne générale : jamais « rediffusion », mais « direct non confirmé » si rien ne confirme le direct."""
    return x["z"][0]["g"] == "algemeen" and (x["e"] - x["s"] >= 3 * 3600000 or bool(LONGUES.search(x["t"])))


def etiqueter(lignes, sur, telenet, journal):
    """live = direct confirmé ; redif = rediffusion ; aucun des deux = on ne sait pas.
    sur(chaîne) : vrai si le guide lu signale lui-même les directs de cette chaîne."""
    passes = {}
    for x in sorted((x for x in lignes if x["s"]), key=lambda x: x["s"]):
        noms = {cle_chaine(z["n"]) for z in x["z"]}
        ailleurs = [d for z in x["z"] for d in voisins(telenet, z, x)]
        sport = x["sport"]
        if any(ailleurs) or any(n in noms and x["s"] - 10 * 60000 <= s <= min(x["e"] - 10 * 60000, x["s"] + 45 * 60000)
                               and sp == sport for n, s, sp in journal):
            x["live"] = True
        affiche = x["t"].lower() if AFFICHE.search(x["t"]) and sport in SPORTS_EQUIPES else None
        deja = affiche in passes and x["s"] - passes[affiche] < 3 * 86400000
        if not x["live"] and not longue_emission(x) and (any(sur(z) for z in x["z"]) or ailleurs or deja):
            x["redif"] = True
        if affiche:
            passes[affiche] = x["s"]
    return lignes


# ------------------------------------ Directs du jour annoncés par la DH / Les Sports+
URL_DH = "https://www.dhnet.be/sports/omnisports/"
CHAINES_DH = {"eén": ["vrt1"], "een": ["vrt1"], "canvas": ["vrtcanvas"], "sporza": ["vrt1", "vrtcanvas"], "eurosport": ["eurosport1", "eurosport2"],
              "bbc 1": ["bbc1"], "bbc 2": ["bbc2"], "holland 1": ["npo1"], "holland 2": ["npo2"], "holland 3": ["npo3"],
              "rtl-tvi": ["rtltvi"], "dazn": []}
SPORTS_DH = [("cyclo-cross", "Veldrijden"), ("euroligue|nba|basket", "Basketbal"), ("foot us", "American football"), ("fl[ée]chettes", "Darts"),
             ("saut [àa] ski|biathlon|ski |combin[ée]|luge|bobsleigh|patinage|skeleton|snowboard|short-?track", "Wintersport"),
             ("[ée]quitation|jumping", "Paardensport"), ("sports de combat|ufc|boxe", "Vechtsport"), ("moto|formule|automobil", "Autosport"),
             ("hockey sur gazon", "Hockey"), ("voile|natation|aviron", "Watersport")]


def lire_journal(aujourdhui):
    """Articles d'hier et d'aujourd'hui (« les directs sport de ce... ») -> [(chaîne, début, sport)]."""
    accueil, directs = telecharger(URL_DH), []
    for jour in (aujourdhui - timedelta(days=1), aujourdhui):
        m = re.search(r"/sports/omnisports/%s/[a-z0-9-]*directs-sport[A-Za-z0-9-]*/?" % jour.strftime("%Y/%m/%d"), accueil)
        if m:
            directs += lire_article(telecharger("https://www.dhnet.be" + m.group(0)), jour)
    if not directs:
        raise ValueError("liste du jour pas encore publiée")
    print(f"DH : {len(directs)} directs annoncés")
    return directs


def lire_article(page, jour):
    directs, rubrique = [], ""
    for bloc in re.findall(r"<(h[2-5]|li|p)\b[^>]*>(.*?)</\1>", page, re.S | re.I):
        texte = propre(re.sub(r"<[^>]+>", " ", bloc[1]))
        m = re.match(r"(\d{1,2})\s?h\s?(\d{2})?\s*:?\s+(.+)$", texte)
        if not m:
            rubrique = texte if len(texte) < 40 else rubrique
            continue
        h = int(m.group(1))
        if h > 23:
            continue
        j = jour + timedelta(days=1) if h < 6 else jour     # « 02h00 » = la nuit suivante
        debut = int(datetime(j.year, j.month, j.day, h, int(m.group(2) or 0), tzinfo=BRUXELLES).timestamp() * 1000)
        quoi = rubrique + " " + m.group(3)
        sport = next((s for motif, s in SPORTS_DH if re.search(motif, quoi, re.I)), None) or trouver_sport(rubrique, m.group(3))
        for nom in re.split(r",", re.sub(r"\([^)]*\)", "", m.group(3))):
            nom = propre(nom).lower()
            # Le premier nom est collé au titre : on garde la chaîne qui termine le texte.
            connu = next((c for c in sorted(CHAINES_DH, key=len, reverse=True) if nom == c or nom.endswith(" " + c)), None)
            autre = re.search(r"(voosport world \d|play sports \d|pickx\+ sports \d+|vtm(?: \d)?|rtl club|rtl plug|la une|tipik|la trois|tf1|"
                              r"france \d|ard|zdf|ketnet|ab3|be 1|npo \d|play \w+)$", nom)
            for c in CHAINES_DH[connu] if connu else [cle_chaine(autre.group(1))] if autre else []:
                directs.append((c, debut, sport))
    return directs


# ---------------------------------------------------------------- Chaînes
def nom_simple(nom):
    """« Play Sports HD1 » -> Play Sports 1 ; « DAZN Pro League 1 FR » -> DAZN Pro League 1"""
    nom = re.sub(r"\s*\bHD\s*(?=\d)", " ", propre(nom))
    nom = re.sub(r"\bEleven (?=Pro League)", "", nom)
    return re.sub(r"[\s.]+(HD|NL|FR|Vl)$", "", re.sub(r"[\s.]+(HD|NL|FR|Vl)$", "", nom, flags=re.I), flags=re.I)


def lire_chaines():
    chaines = {}
    for c in json.loads(telecharger(URL_CHAINES)):
        nr, nom = c.get("logicalChannelNumber"), propre(c.get("name"))
        if not nr or not nom:
            continue
        n = nom_simple(nom)
        chaines[c["id"]] = {"n": n, "l": "FR" if re.search(r"[\s.]FR$", nom) else "", "nr": nr, "r": "",
                            "g": "premium" if PREMIUM.search(n) else "sport" if AUTRES_SPORT.search(n) else "algemeen"}
    if len(chaines) < 40:
        raise ValueError(f"seulement {len(chaines)} chaînes trouvées")
    return chaines


def lire_regions(chaines):
    """Numéros de Bruxelles et de Wallonie : {"wallonie": {"DAZN 1|NL": 725, ...}, "bruxelles": {...}}."""
    numeros, inconnues = {}, []
    for c in chaines:
        nom = c["n"].lower()
        cle = nom + " fr" if c["l"] == "FR" and nom + " fr" in BRUXELLES_WALLONIE else nom
        if cle not in BRUXELLES_WALLONIE:
            if c["nr"] < 800:           # 800+ = adultes et radios
                inconnues.append(c["n"])
        elif BRUXELLES_WALLONIE[cle]:
            numeros[f"{c['n']}|{c['l']}"] = BRUXELLES_WALLONIE[cle]
    print(f"Bruxelles et Wallonie : {len(numeros)} numéros, chaînes absentes de la liste : {', '.join(inconnues) or 'aucune'}")
    return {"wallonie": numeros, "bruxelles": numeros}


# ------------------------------------------------------------------ Guide
def garder(e, chaine, retires):
    """Transforme une émission du guide en ligne de la page, ou None."""
    titre, detail = propre(e.get("title")), propre(e.get("seriesName"))
    if e.get("isAdult") or not titre or VIDES.search(titre):
        return None
    equipes = bool(e.get("isSportsTeamEvent"))
    direct = bool(e.get("isLive"))
    if chaine["g"] == "algemeen" and not (equipes or e.get("isSportsSportEvent") or EMISSION_SPORT.search(titre)):
        return None
    if SANS_INTERET.search(detail) or detail.lower() == titre.lower():
        detail = ""
    sport = trouver_sport(titre, detail) or ("Paardensport" if chaine["n"].startswith("Horse") else "Andere sport")
    if (equipes or (sport in SPORTS_EQUIPES and AFFICHE.search(detail))) and detail:
        titre, detail = detail, titre       # l'affiche en grand, la compétition en dessous
    raison = raison_retrait(titre, detail, sport, (e["endTime"] - e["startTime"]) / 60, direct, chaine["g"] == "premium", "",
                            equipes, bool(e.get("isSportsSportEvent")))
    d, f = (datetime.fromtimestamp(e[c], BRUXELLES) for c in ("startTime", "endTime"))
    x = {"d": d.date().isoformat(), "h": d.strftime("%H:%M"), "f": f.strftime("%H:%M"),
         "s": e["startTime"] * 1000, "e": e["endTime"] * 1000, "sport": sport,
         "t": titre, "st": detail, "live": direct, "z": [chaine]}
    return None if raison and noter_retrait(retires, x, raison, chaine) else x


def regrouper(lignes):
    """Même émission au même moment sur plusieurs chaînes = une seule ligne."""
    lignes.sort(key=lambda x: (x["s"], x["z"][0]["nr"]))
    resultat = []
    for x in lignes:
        for y in reversed(resultat):
            if x["s"] - y["s"] > 30 * 60 * 1000:
                continue
            if (y["t"].lower() == x["t"].lower() and y["live"] == x["live"] and y["sport"] == x["sport"]
                    and y.get("redif") == x.get("redif") and (x["live"] or y["st"] == x["st"] or AFFICHE.search(x["t"]))
                    and not [z for z in x["z"] if z in y["z"]]):
                y["z"] += x["z"]
                y["e"], y["f"] = max((y["e"], y["f"]), (x["e"], x["f"]))
                break
        else:
            resultat.append(x)
    # Émission découpée en morceaux qui se suivent sur la même chaîne = une seule ligne.
    suite = []
    for y in resultat:
        y["z"].sort(key=lambda z: z["nr"])
        x = next((x for x in suite[-60:] if x["e"] == y["s"] and x["t"] == y["t"] and x["st"] == y["st"] and x["z"] == y["z"]
                  and x["sport"] == y["sport"] and not y["live"]), None)
        if x:
            x["e"], x["f"] = y["e"], y["f"]
        else:
            suite.append(y)
    return suite


def lire_guide(aujourdhui):
    chaines = lire_chaines()
    lignes, vus, emissions, retires, rates, dernier = [], set(), [], Counter(), 0, aujourdhui
    langues = {canal: Counter() for canal in chaines}
    premier = datetime(aujourdhui.year, aujourdhui.month, aujourdhui.day, tzinfo=timezone.utc) - timedelta(hours=6)
    for i in range(JOURS * 4 + 1):      # un fichier par tranche de 6 heures (heure UTC)
        tranche = premier + timedelta(hours=6 * i)
        time.sleep(0.5)
        try:
            entrees = json.loads(telecharger(f"{URL_GUIDE}{tranche:%Y%m%d%H}0000")).get("entries") or []
        except (OSError, ValueError) as e:
            rates += 1
            print(f"Note : tranche {tranche:%d/%m %Hh} non lue ({e})")
            continue
        for entree in entrees:
            canal = entree.get("channelId")
            if canal not in chaines:
                continue
            for e in entree.get("events") or []:
                cle = (canal, e.get("startTime"))
                if not cle[1] or not e.get("endTime") or cle in vus:
                    continue
                vus.add(cle)
                dernier = max(dernier, datetime.fromtimestamp(cle[1], BRUXELLES).date())
                for a in (e.get("audioLanguages") or [])[:1]:
                    langues[canal][a.get("lang", "").upper()] += 1
                emissions.append((canal, e["startTime"] * 1000, e["endTime"] * 1000, "", bool(e.get("isLive"))))
                ligne = garder(e, chaines[canal], retires)
                if ligne:
                    lignes.append(ligne)
    if rates > 8 or not lignes:
        raise ValueError(f"{rates} tranches non lues, {len(lignes)} émissions de sport")
    for canal, c in chaines.items():    # langue : celle du nom, sinon la plus fréquente à l'antenne
        c["l"] = c["l"] or (langues[canal].most_common(1) or [("--", 0)])[0][0] or "--"
    print(f"Guide : {len(chaines)} chaînes, {len(vus)} émissions, {len(lignes)} de sport")
    directs = index_directs([(chaines[c]["n"], chaines[c]["l"], *reste) for c, *reste in emissions])
    return {"lignes": lignes, "directs": directs, "retires": retires, "jusqu_au": min(dernier, aujourdhui + timedelta(days=JOURS - 1)).isoformat(),
            "chaines": sorted(chaines.values(), key=lambda c: c["nr"])}


# ------------------------------------------------- Calendrier Play Sports
class LecteurTelenet(HTMLParser):
    """Transforme la page en lignes : ('h2'|'p'|'autre', texte)."""
    BLOCS = {"div", "section", "table", "tr", "td", "th", "ul", "li", "h1", "h3", "h4", "h5", "h6"}

    def __init__(self):
        super().__init__()
        self.lignes, self.tampon, self.mode, self.muet = [], [], "autre", 0

    def vider(self):
        texte = propre("".join(self.tampon))
        if texte:
            self.lignes.append((self.mode, texte))
        self.tampon = []

    def handle_starttag(self, tag, attrs):
        if tag in ("script", "style"):
            self.muet += 1
        elif tag == "br" or tag in self.BLOCS:
            self.vider()
        elif tag in ("h2", "p"):
            self.vider()
            self.mode = tag

    def handle_endtag(self, tag):
        if tag in ("script", "style"):
            self.muet = max(0, self.muet - 1)
        elif tag in ("h2", "p"):
            self.vider()
            self.mode = "autre"
        elif tag in self.BLOCS:
            self.vider()

    def handle_data(self, data):
        if not self.muet:
            self.tampon.append(data)


LIGNE_TELENET = re.compile(r"^(\d{1,2})/(\d{1,2})\s+(.+?)\s+(\d{1,2})\s*[uUhH:]\s*(\d{2})\s*\|\s*(.+)$")


def deviner_annee(jour, mois, aujourdhui):
    options = []
    for annee in (aujourdhui.year - 1, aujourdhui.year, aujourdhui.year + 1):
        try:
            options.append(date(annee, mois, jour))
        except ValueError:
            pass
    return min(options, key=lambda d: abs((d - aujourdhui).days))


def lire_calendrier(page, aujourdhui):
    """Directs annoncés : liste de (chaîne, début en millisecondes)."""
    lecteur = LecteurTelenet()
    lecteur.feed(page)
    lecteur.vider()
    directs = []
    for _, texte in lecteur.lignes:
        m = LIGNE_TELENET.match(texte)
        if m:
            jour, mois, _, h, mn, noms = m.groups()
            j = deviner_annee(int(jour), int(mois), aujourdhui)
            debut = datetime(j.year, j.month, j.day, int(h), int(mn), tzinfo=BRUXELLES)
            directs += [(nom_simple(n).lower(), int(debut.timestamp() * 1000))
                        for n in re.split(r"\s*(?:,|&|\+| en )\s*", noms) if n.strip()]
    if not directs:
        raise ValueError("aucune ligne trouvée : la page a peut-être changé")
    return directs


def jumeler(lignes):
    """La même émission sur la version FR et la version NL d'une chaîne = une seule ligne, deux numéros.
    Les titres peuvent être différents : on compare la chaîne, l'heure et le sport."""
    lignes.sort(key=lambda x: x["s"])
    resultat = []
    for x in lignes:
        z = x["z"][0]
        x["titres"] = {z["l"]: [x["t"], x["st"]]}
        for y in [y for y in resultat[-200:] if x["s"] - y["s"] <= 20 * 60000]:
            a = y["z"][0]
            memes_heures = abs(x["s"] - y["s"]) <= 5 * 60000 and abs(x["e"] - y["e"]) <= 10 * 60000
            if (len(y["z"]) == 1 and a["n"] == z["n"] and {a["l"], z["l"]} == {"FR", "NL"} and x["s"] < y["e"]
                    and (x["sport"] == y["sport"] or memes_heures)):
                y["z"].append(z)
                y["titres"].update(x["titres"])
                y["live"] = y["live"] or x["live"]
                if y["sport"] == "Andere sport":
                    y["sport"] = x["sport"]
                y["e"], y["f"] = max((y["e"], y["f"]), (x["e"], x["f"]))
                break
        else:
            resultat.append(x)
    return resultat


# ----------------------------------------------------------------- Écriture
def ancien_programme():
    try:
        texte = SORTIE.read_text(encoding="utf-8").strip()
        return json.loads(texte[len(PREFIXE):].rstrip(";"))
    except (OSError, ValueError):
        return {}


def retires_lisibles(lu, total):
    """Ce qui n'est pas affiché, pour contrôle : « raison | chaîne | titre » et le nombre de passages."""
    for source in lu.values():
        total.update(source.get("retires", {}) if isinstance(source, dict) else {})
    return dict(total.most_common(400))


def construire(sources, maintenant, ancien):
    lu, etat, erreurs = {}, {}, []
    for nom, fonction in sources.items():
        try:
            lu[nom] = fonction(maintenant.date())
            etat[nom] = {"ok": True, "lu_le": maintenant.isoformat(timespec="minutes")}
        except Exception as e:  # une source en panne ne doit pas vider la page
            if nom == "journal":        # la DH ne sert qu'à confirmer : son absence n'est pas une erreur
                print("Note : DH non lue,", e)
                continue
            erreurs.append(f"{nom} : {e}")
            etat[nom] = {"ok": False, "lu_le": ancien.get("sources", {}).get(nom, {}).get("lu_le")}
    retires = Counter()
    if "guide" in lu:
        guide = lu["guide"]
        par_chaine = Counter()
        # Le calendrier Play Sports confirme aussi des directs : (chaîne, début) à 20 minutes près.
        for x in guide["lignes"]:
            z = x["z"][0]
            x["live"] = x["live"] or (z["g"] == "premium" and any(n == z["n"].lower() and abs(d - x["s"]) <= 20 * 60000
                                                                  for n, d in lu.get("calendrier", [])))
            par_chaine[x["z"][0]["nr"], x["live"]] += 1
        controle = {str(c["nr"]): [c["n"], par_chaine[c["nr"], True], par_chaine[c["nr"], False]]
                    for c in guide["chaines"] if c["g"] != "algemeen"}      # [nom, directs, autres] selon le guide
        items = regrouper(ecarter(etiqueter(jumeler(guide["lignes"]), lambda z: z["g"] == "premium", guide["directs"], lu.get("journal", [])), retires))
        chaines, jusqu_au = guide["chaines"], guide["jusqu_au"]
    else:
        items, chaines, controle = (ancien.get(c, v) for c, v in (("items", []), ("chaines", []), ("controle", {})))
        jusqu_au = ancien.get("jusqu_au") or (maintenant.date() - timedelta(days=1)).isoformat()
    debut = int(maintenant.timestamp() * 1000)
    items = [x for x in items if x["e"] > debut and x["d"] <= jusqu_au]
    items.sort(key=lambda x: (x["d"], x["h"], x["z"][0]["nr"]))
    for x in items:
        if len(x.get("titres", {})) < 2:    # titre propre à chaque langue, seulement s'il y en a deux
            x.pop("titres", None)
    return {"sources": etat, "jusqu_au": jusqu_au, "controle": controle, "chaines": chaines, "items": items,
            "regions": lire_regions(chaines), "retires": retires_lisibles(lu, retires)}, erreurs


def ecrire(programme):
    SORTIE.write_text(PREFIXE + json.dumps(programme, ensure_ascii=False, separators=(",", ":")) + ";\n",
                      encoding="utf-8")


def main():
    programme, erreurs = construire({
        "guide": lire_guide,
        "calendrier": lambda j: lire_calendrier(telecharger(URL_CALENDRIER), j),
        "journal": lire_journal,
    }, datetime.now(BRUXELLES), ancien_programme())
    ecrire(programme)
    print(f"{len(programme['items'])} lignes écrites dans {SORTIE.name}")
    for sport, n in Counter(x["sport"] for x in programme["items"]).most_common():
        print(f"  {n:4} {sport}")
    for e in erreurs:
        print("ERREUR", e, file=sys.stderr)
    return 1 if erreurs else 0


if __name__ == "__main__":
    sys.exit(main())
