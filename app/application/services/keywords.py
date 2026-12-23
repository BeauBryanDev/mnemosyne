
import re
import unicodedata

STOPWORDS = frozenset(
    """
    que como cual cuales cuando donde quien por para con sin sobre entre desde hasta
    los las una uno unos unas del sus mis tus este esta estos estas ese esa eso
    aquel aquella pero porque muy mas algo todo hay fue ser son era han
    guardado guarde pienso pense recuerdo recuerdos pensamiento pensamientos
    the and for with about what which when where who how that this these those
    are was were has have had from into you your his her their our mine yours theirs ours
    saved memory memories thought thoughts
    """.split()
)


def fold(text: str) -> str:
    decomposed = unicodedata.normalize("NFD", text.lower())
    return "".join(char for char in decomposed if not unicodedata.combining(char))


def extract_keywords(query: str) -> str:
    words = re.findall(r"\w+", query)
    return " ".join(
        word for word in words if len(word) > 2 and fold(word) not in STOPWORDS
    )