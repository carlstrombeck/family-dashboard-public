"""The order things come in at a Swedish supermarket, and adding up what several dishes need.

A list of words, not AI: what's on the family's lists stays in the dashboard. A compound belongs with its last part
("rödlök" with "lök") unless it's listed itself ("kokosmjölk"), and otherwise with its first ("laxfilé" with "lax").
"""

from __future__ import annotations

import re
from collections.abc import Sequence

from .words import same_thing

# Section by section, the way you walk through the shop.
SECTIONS = {
    "Frukt & grönt": """äpple päron banan apelsin clementin mandarin satsuma citron lime druva vindruva melon ananas mango
        kiwi avokado jordgubbe hallon blåbär nektarin persika plommon granatäpple tomat gurka paprika sallad isberg ruccola
        spenat broccoli blomkål kål lök purjo morot morötter potatis palsternacka rödbeta rödbetor selleri squash zucchini
        aubergine majskolv svamp champinjon ingefära chili basilika persilja dill koriander timjan rosmarin mynta gräslök
        sparris haricots sockerärter böngroddar grönsak grönsaker frukt örter pumpa fänkål rädisa rädisor""",
    "Bröd": """bröd limpa tortilla bulle fralla fralle baguette tekaka croissant skorpa skorpor focaccia bagel pita
        semla semlor kanelbulle knäcke rostbröd polarbröd lingongrova""",
    "Kött & chark": """färs kött köttfärs fläsk kotlett karré bacon skinka korv leverpastej salami kyckling kalkon lamm
        entrecote entrecôte biff högrev grytbitar köttbulle pålägg revben revbensspjäll falukorv schnitzel hamburgare
        burgare nötkött pulled kassler chorizo""",
    "Fisk": """fisk lax torsk sej räka räkor sill ansjovis kolja rödspätta skaldjur musslor kräftor röding fiskfilé""",
    "Mejeri & ägg": """mjölk fil gräddfil yoghurt yogurt grädde fraiche smör margarin bregott ost mozzarella parmesan
        halloumi keso kvarg ägg jäst juice havremjölk havredryck havregrädde kaviar färskost philadelphia tofu cheddar
        hummus smoothie fetaost feta ricotta mascarpone""",
    "Skafferi": """pasta spaghetti makaron makaroner ris nudlar nudel couscous bulgur quinoa lins bönor böna kikärta kikärtor
        kokosmjölk buljong fond soja sojasås olja vinäger mjöl socker salt peppar krydda kanel kardemumma vaniljsocker
        pulver havregryn gryn müsli flingor cornflakes sylt marmelad honung jordnötssmör nutella ketchup senap majonnäs
        pesto taco salsa kaffe te kakao russin nöt nötter mandel mandlar ströbröd lasagneplattor majs oliv oliver kapris
        saltgurka ättiksgurka smörgåsgurka bostongurka äppelmos tomatpuré tonfisk makrill fiskbullar sås curry sirap
        risotto risgrynsgröt gröt kokos sesamfrö frön frö gelatin buljongtärning ärtsoppa krossade_tomater
        passerade_tomater på_burk sweet_chili crushed_tomatoes inlagd_gurka inlagda_gurkor konserv kikärter potatismjöl
        bakpulver bikarbonat popcornmajs""",
    "Dryck & godis": """läsk cola coca vatten loka ramlösa öl lättöl folköl cider saft vin rödvin vittvin chips popcorn godis
        choklad kex kaka kakor glögg pepparkaka pepparkakor ostbågar tuggummi julmust påskmust must snacks dipp
        lakrits sodavatten""",
    "Frys": """glass fiskpinnar pommes strips pizza ärta ärtor wokgrönsaker vårrullar potatisbullar isbitar
        smördeg filodeg fryst_ frysta_ djupfryst""",
    "Barn & hygien": """blöja blöjor våtservett våtservetter välling barnmat tandkräm tandborste tandborstar schampo balsam
        tvål duschkräm deodorant binda bindor tampong tamponger bomull plåster alvedon ipren solkräm handkräm rakblad
        klämmisar klämmis hudkräm tandtråd""",
    "Hushåll": """diskmedel tvättmedel sköljmedel rengöringsmedel medel disktablett disktabletter papper toapapper
        toalettpapper hushållspapper servett servetter påse påsar soppåsar folie plastfolie disksvamp disktrasa trasa
        glödlampa glödlampor lampa batteri batterier ljus värmeljus tändsticka tändstickor kattmat hundmat kattsand
        tvättpulver blomma blommor blomjord allrent klorin""",
}
OPEN_ENDINGS = "a an or orna e en ar arna er erna et n r t s na".split()


def _pattern(entry: str) -> tuple[int, re.Pattern[str], re.Pattern[str]]:
    """(how much of a word it explains, the word ends with it, the word starts with it)"""
    stem = entry[:-1] if len(entry) > 3 and entry[-1] in "ae" else entry
    ending = f"(?:{'|'.join(OPEN_ENDINGS)})?"
    whole = "^" if len(entry) < 3 else ""  # "te" and "öl" only as words of their own
    return len(entry), re.compile(f"{whole}{re.escape(stem)}{ending}$"), re.compile(f"^{re.escape(stem)}")


_WORDS = [(section, *_pattern(entry)) for section, entries in enumerate(SECTIONS.values())
          for entry in entries.split() if "_" not in entry]
_PHRASES = [(section, entry.replace("_", " ")) for section, entries in enumerate(SECTIONS.values())
            for entry in entries.split() if "_" in entry]


def section(text: str) -> int | None:
    """Which part of the shop something is in, or None if it's anybody's guess."""
    text = " ".join(re.sub(r"[^\w]+", " ", text.casefold()).split())
    for number, phrase in _PHRASES:
        if f" {phrase}" in f" {text}":
            return number
    words = [word for word in text.split() if not word[0].isdigit()]
    for ends in (True, False):
        best = None
        for number, length, tail, head in _WORDS:
            if (best is None or length > best[0]) and any((tail if ends else head).search(word) for word in words):
                if ends or length >= 3:
                    best = (length, number)
        if best:
            return best[1]
    return None


def shop_order(texts: Sequence[str]) -> list[int]:
    """The indexes of these things in the order they come in the shop; what isn't known stays last, as it was."""
    known = [section(text) for text in texts]
    return sorted(range(len(texts)), key=lambda i: len(SECTIONS) if known[i] is None else known[i])


def worth_sorting(texts: Sequence[str]) -> bool:
    """Enough groceries, and not in order already."""
    if len(texts) < 4 or sum(section(text) is not None for text in texts) < 0.6 * len(texts):
        return False
    return shop_order(texts) != list(range(len(texts)))


_AMOUNT = re.compile(r"(.+?),\s*(\d+(?:[.,]\d+)?)\s*([^\W\d].*)?")
_SAME_UNIT = {"kg": ("g", 1000), "hg": ("g", 100), "g": ("g", 1), "l": ("dl", 10), "dl": ("dl", 1), "cl": ("dl", 0.1)}


def _amount(number: float, unit: str) -> str:
    if (unit, number >= 1000) == ("g", True):
        number, unit = number / 1000, "kg"
    elif (unit, number >= 10) == ("dl", True):
        number, unit = number / 10, "l"
    return f"{round(number, 2):g} {unit}".strip().replace(".", ",")


def add_up(things: Sequence[str]) -> list[str]:
    """Each thing once: "Grädde, 2 dl" and "Grädde, 3 dl" are "Grädde, 5 dl"."""
    total: list[dict] = []
    for text in things:
        found = _AMOUNT.fullmatch(text.strip())
        name = found[1] if found else text.split(",")[0].strip()
        unit, times = _SAME_UNIT.get((found[3] or "").strip(), ((found[3] or "").strip(), 1)) if found else ("", 1)
        number = float(found[2].replace(",", ".")) * times if found else None
        same = next((t for t in total if same_thing(t["name"], name) and (t["unit"] == unit or None in (number, t["number"]))), None)
        if same is None:
            total.append({"name": name, "number": number, "unit": unit, "text": text.strip()})
        elif number is not None and same["number"] is not None:
            same["number"] += number
            same["text"] = f"{same['name']}, {_amount(same['number'], unit)}"
        elif number is not None:  # "Salt" and "Salt, 1 kg"
            same.update(number=number, unit=unit, text=text.strip())
    return [t["text"] for t in total]
