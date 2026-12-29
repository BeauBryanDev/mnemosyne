
import re

# Spots notes that seem to hold a credential, so they are never indexed.

KNOWN_TOKENS = re.compile(
    r"""
    \bsk-[A-Za-z0-9_-]{16,}
    | \b[rs]k_(?:live|test)_[A-Za-z0-9]{16,}
    | \bgh[pousr]_[A-Za-z0-9]{20,}
    | \bgithub_pat_[A-Za-z0-9_]{20,}
    | \bglpat-[A-Za-z0-9_-]{16,}
    | \b(?:AKIA|ASIA)[A-Z0-9]{16}\b
    | \bAIza[A-Za-z0-9_-]{30,}
    | \bxox[abprs]-[A-Za-z0-9-]{10,}
    | \bhf_[A-Za-z0-9]{20,}
    | \bnpm_[A-Za-z0-9]{30,}
    | \beyJ[A-Za-z0-9_-]{10,}\.eyJ[A-Za-z0-9_-]{10,}\.
    | -----BEGIN\ [A-Z ]*PRIVATE\ KEY-----
    | ://[^\s/:@<>{}$]+:[^\s/@<>{}$]{4,}@
    """,
    re.VERBOSE,
)

LABELED_VALUE = re.compile(
    r"""
    (?:password|passwd|passphrase|pwd|contrase[nñ]a|clave|secret|token
       |api[ _-]?key|access[ _-]?key)
    [\w-]*[*_`"']*\s*[:=]\s*[*_`"']*
    (?P<value>[^\s`"',;|]{6,})
    """,
    re.VERBOSE | re.IGNORECASE,
)

PLACEHOLDER = re.compile(
    r"^[<\[{$(%]|^(?:your|my|tu|mi)[_-]|example|changeme|placeholder|x{4}|\*{3}|\.{3}"
    r"|[()\[\]{}]|^https?://|^(?:os|process|settings|config|self|env)\.",
    re.IGNORECASE,
)


def has_credential(text: str) -> bool:
    if KNOWN_TOKENS.search(text):
        return True
    return any(_looks_secret(m["value"]) for m in LABELED_VALUE.finditer(text))


def _looks_secret(value: str) -> bool:
    if PLACEHOLDER.search(value):
        return False
    has_letter = any(char.isalpha() for char in value)
    has_digit = any(char.isdigit() for char in value)
    has_symbol = any(char in "!@#$%^&*+?~" for char in value)
    
    return has_letter and (has_digit or has_symbol)
