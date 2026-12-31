#!/usr/bin/env python3
"""Programme sport des chaînes Telenet (Flandre) : Play Sports, DAZN, Eurosport et chaînes générales.

  - guide      : guide TV public de Telenet. Donne les numéros, les heures, les équipes et le direct.
  - calendrier : calendrier Play Sports, pour confirmer les directs de la semaine en cours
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
JOURS = 8
SORTIE = Path(__file__).resolve().parent / "programme.js"
PREFIXE = "window.PROGRAMME = "
BRUXELLES = ZoneInfo("Europe/Brussels")

PREMIUM = re.compile(r"^(play sports|dazn|voo ?sport)", re.I)      # le direct y est exigé
AUTRES_SPORT = re.compile(r"eurosport|sport 10|\bw[- ]?sport|motorvision|motor vision|automoto|horse", re.I)
VIDES = re.compile(r"^(play sports( open| dagpas)?|geen uitzending|fin des programmes|einde uitzending|programma.s .*|(eurosport )?(nieuws|news)|the minute|teleshopping)$", re.I)
EMISSION_SPORT = re.compile(r"\bsporza\b|studio sport|\bnos sport\b|\bsportschau\b|match of the day|final score", re.I)
SANS_INTERET = re.compile(r"^(aflevering|épisode|episode|folge)\s*\d+$", re.I)
RESUMES = re.compile(r"r[ée]tro sport|samenvatting|jaaroverzicht|highlights|hoogtepunten|\bbest of\b|matchdag|weekly|"
                     r"match of the day|final score|\bpodcast\b|\br[ée]sum[ée]", re.I)
MAGAZINES = "Samenvattingen en magazines"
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


# ------------------------------------------------------------------ Guide
def garder(e, chaine):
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
    if not direct and RESUMES.search(titre + " " + detail):
        sport = MAGAZINES
    if equipes and detail:
        titre, detail = detail, titre       # l'affiche en grand, la compétition en dessous
    d, f = (datetime.fromtimestamp(e[c], BRUXELLES) for c in ("startTime", "endTime"))
    return {"d": d.date().isoformat(), "h": d.strftime("%H:%M"), "f": f.strftime("%H:%M"),
            "s": e["startTime"] * 1000, "e": e["endTime"] * 1000, "sport": sport,
            "t": titre, "st": detail, "live": direct, "z": [chaine], "sur": equipes or bool(e.get("isSportsSportEvent"))}


def regrouper(lignes):
    """Même émission au même moment sur plusieurs chaînes = une seule ligne."""
    lignes.sort(key=lambda x: (x["s"], x["z"][0]["nr"]))
    resultat = []
    for x in lignes:
        for y in reversed(resultat):
            if x["s"] - y["s"] > 30 * 60 * 1000:
                continue
            if (y["t"].lower() == x["t"].lower() and y["live"] == x["live"] and y["sport"] == x["sport"]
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
        x = next((x for x in suite[-60:] if x["e"] == y["s"] and x["t"] == y["t"] and x["z"] == y["z"]
                  and x["sport"] == y["sport"] and not y["live"]), None)
        if x:
            x["e"], x["f"] = y["e"], y["f"]
        else:
            suite.append(y)
    return suite


def lire_guide(aujourdhui):
    chaines = lire_chaines()
    lignes, vus, rates, dernier = [], set(), 0, aujourdhui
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
                ligne = garder(e, chaines[canal])
                if ligne:
                    lignes.append(ligne)
    if rates > 8 or not lignes:
        raise ValueError(f"{rates} tranches non lues, {len(lignes)} émissions de sport")
    for canal, c in chaines.items():    # langue : celle du nom, sinon la plus fréquente à l'antenne
        c["l"] = c["l"] or (langues[canal].most_common(1) or [("--", 0)])[0][0] or "--"
    print(f"Guide : {len(chaines)} chaînes, {len(vus)} émissions, {len(lignes)} de sport")
    return {"lignes": lignes, "jusqu_au": min(dernier, aujourdhui + timedelta(days=JOURS - 1)).isoformat(),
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
                    and x["sur"] == y["sur"] and (x["sport"] == y["sport"] or memes_heures)):
                y["z"].append(z)
                y["titres"].update(x["titres"])
                y["live"] = y["live"] or x["live"]
                y["sur"] = y["sur"] or x["sur"]
                if y["sport"] == "Andere sport":
                    y["sport"] = x["sport"]
                y["e"], y["f"] = max((y["e"], y["f"]), (x["e"], x["f"]))
                break
        else:
            resultat.append(x)
    return resultat


def vrai_direct(x):
    """Écarte les plateaux et les petits remplissages annoncés « en direct » sur Play Sports et DAZN."""
    minutes = (x["e"] - x["s"]) / 60000
    return x["live"] and minutes >= (40 if x["sur"] else 60)


def confirmer(lignes, directs):
    """Une émission premium est gardée si le guide ou le calendrier la donne en direct."""
    confirmes = 0
    for x in lignes:
        z = x["z"][0]
        if z["g"] == "premium" and not x["live"] and any(
                n == z["n"].lower() and abs(d - x["s"]) <= 20 * 60000 for n, d in directs):
            x["live"], x["sur"], confirmes = True, True, confirmes + 1
            if x["sport"] == MAGAZINES:
                x["sport"] = trouver_sport(x["t"], x["st"]) or "Andere sport"
    print(f"Calendrier : {len(directs)} directs annoncés, {confirmes} ajoutés à ceux du guide")
    return [x for x in lignes if vrai_direct(x) or x["z"][0]["g"] != "premium"]


# ----------------------------------------------------------------- Écriture
def ancien_programme():
    try:
        texte = SORTIE.read_text(encoding="utf-8").strip()
        return json.loads(texte[len(PREFIXE):].rstrip(";"))
    except (OSError, ValueError):
        return {}


def construire(sources, maintenant, ancien):
    lu, etat, erreurs = {}, {}, []
    for nom, fonction in sources.items():
        try:
            lu[nom] = fonction(maintenant.date())
            etat[nom] = {"ok": True, "lu_le": maintenant.isoformat(timespec="minutes")}
        except Exception as e:  # une source en panne ne doit pas vider la page
            erreurs.append(f"{nom} : {e}")
            etat[nom] = {"ok": False, "lu_le": ancien.get("sources", {}).get(nom, {}).get("lu_le")}
    if "guide" in lu:
        guide = lu["guide"]
        par_chaine = Counter()
        for x in guide["lignes"]:
            par_chaine[x["z"][0]["nr"], x["live"]] += 1
        controle = {str(c["nr"]): [c["n"], par_chaine[c["nr"], True], par_chaine[c["nr"], False]]
                    for c in guide["chaines"] if c["g"] != "algemeen"}      # [nom, directs, autres] selon le guide
        items = regrouper(confirmer(jumeler(guide["lignes"]), lu.get("calendrier", [])))
        chaines, jusqu_au = guide["chaines"], guide["jusqu_au"]
    else:
        items, chaines, controle = (ancien.get(c, v) for c, v in (("items", []), ("chaines", []), ("controle", {})))
        jusqu_au = ancien.get("jusqu_au") or (maintenant.date() - timedelta(days=1)).isoformat()
    debut = int(maintenant.timestamp() * 1000)
    items = [x for x in items if x["e"] > debut and x["d"] <= jusqu_au]
    items.sort(key=lambda x: (x["d"], x["h"], x["z"][0]["nr"]))
    for x in items:
        x.pop("sur", None)
        if len(x.get("titres", {})) < 2:    # titre propre à chaque langue, seulement s'il y en a deux
            x.pop("titres", None)
    return {"sources": etat, "jusqu_au": jusqu_au, "controle": controle, "chaines": chaines, "items": items}, erreurs


def ecrire(programme):
    SORTIE.write_text(PREFIXE + json.dumps(programme, ensure_ascii=False, separators=(",", ":")) + ";\n",
                      encoding="utf-8")


def main():
    programme, erreurs = construire({
        "guide": lire_guide,
        "calendrier": lambda j: lire_calendrier(telecharger(URL_CALENDRIER), j),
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
