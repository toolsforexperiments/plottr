"""
plottr.utils.latex — Lightweight LaTeX-to-HTML conversion for plot labels.

Converts common LaTeX notation used in physics labels into HTML that Qt's
rich text renderer can display (for pyqtgraph axis labels, titles, etc.).

Greek letters and common math symbols are mapped to Unicode with a small
built-in table, and subscript/superscript braces become HTML ``<sub>``/``<sup>``
tags.
"""
import re
import unicodedata

_GREEK_LETTERS = (
    'alpha', 'beta', 'gamma', 'delta', 'epsilon', 'zeta', 'eta', 'theta',
    'iota', 'kappa', 'lambda', 'mu', 'nu', 'xi', 'omicron', 'pi', 'rho',
    'sigma', 'tau', 'upsilon', 'phi', 'chi', 'psi', 'omega',
)


def _greek_symbols() -> dict[str, str]:
    symbols = {}
    for name in _GREEK_LETTERS:
        # Unicode spells lambda as "LAMDA".
        unicode_name = 'LAMDA' if name == 'lambda' else name.upper()
        symbols[name] = unicodedata.lookup(f'GREEK SMALL LETTER {unicode_name}')
        symbols[name.capitalize()] = unicodedata.lookup(
            f'GREEK CAPITAL LETTER {unicode_name}')
    return symbols


_SYMBOLS: dict[str, str] = {
    **_greek_symbols(),
    # LaTeX's \phi is the closed (stroked) form; \varphi is the open one.
    'phi': '\u03d5',
    'varphi': '\u03c6',
    'varepsilon': '\u03b5',
    'vartheta': '\u03d1',
    'varkappa': '\u03f0',
    'varpi': '\u03d6',
    'varrho': '\u03f1',
    'varsigma': '\u03c2',
    'hbar': '\u210f',
    'ell': '\u2113',
    'Re': '\u211c',
    'Im': '\u2111',
    'AA': '\u00c5',
    'partial': '\u2202',
    'nabla': '\u2207',
    'infty': '\u221e',
    'int': '\u222b',
    'oint': '\u222e',
    'sum': '\u2211',
    'prod': '\u220f',
    'sqrt': '\u221a',
    'pm': '\u00b1',
    'mp': '\u2213',
    'times': '\u00d7',
    'cdot': '\u22c5',
    'div': '\u00f7',
    'approx': '\u2248',
    'sim': '\u223c',
    'simeq': '\u2243',
    'propto': '\u221d',
    'equiv': '\u2261',
    'neq': '\u2260',
    'ne': '\u2260',
    'leq': '\u2264',
    'le': '\u2264',
    'geq': '\u2265',
    'ge': '\u2265',
    'll': '\u226a',
    'gg': '\u226b',
    'in': '\u2208',
    'perp': '\u22a5',
    'parallel': '\u2225',
    'emptyset': '\u2205',
    'forall': '\u2200',
    'exists': '\u2203',
    'degree': '\u00b0',
    'circ': '\u2218',
    'prime': '\u2032',
    'dagger': '\u2020',
    'cdots': '\u22ef',
    'ldots': '\u2026',
    'dots': '\u2026',
    'langle': '\u27e8',
    'rangle': '\u27e9',
    'to': '\u2192',
    'rightarrow': '\u2192',
    'leftarrow': '\u2190',
    'leftrightarrow': '\u2194',
    'Rightarrow': '\u21d2',
    'uparrow': '\u2191',
    'downarrow': '\u2193',
    'quad': '\u2003',
    'qquad': '\u2003\u2003',
    # Sizing commands: the delimiter that follows is kept as-is.
    'left': '',
    'right': '',
}

_SPACING = {',': '\u2009', ':': '\u205f', ';': '\u2004', '!': ''}

# Combining characters appended to the braced argument.
_ACCENTS = {
    'overline': '\u0305',
    'bar': '\u0305',
    'hat': '\u0302',
    'tilde': '\u0303',
    'ddot': '\u0308',
    'dot': '\u0307',
    'vec': '\u20d7',
}

_ACCENT_PATTERN = re.compile(r'\\(' + '|'.join(_ACCENTS) + r')\{([^}]*)\}')
_FONT_PATTERN = re.compile(
    r'\\(?:mathrm|mathit|mathbf|mathsf|mathtt|text|textrm|operatorname)'
    r'\{([^}]*)\}')
_SPACING_PATTERN = re.compile(r'\\([,:;!])')
# Whole command names only, so e.g. \omicron is never read as \o + "micron".
_COMMAND_PATTERN = re.compile(r'\\([a-zA-Z]+)')

_LATEX_INDICATOR = re.compile(
    r'\\[a-zA-Z]'   # backslash command  (\alpha, \frac, …)
    r'|\$'           # dollar-sign math delimiter
    r'|_\{'          # braced subscript   _{...}
    r'|\^\{'         # braced superscript ^{...}
)


def latex_to_html(text: str) -> str:
    """Convert LaTeX-like notation in *text* to HTML suitable for Qt rich text.

    The conversion is only applied when the string contains recognisable LaTeX
    syntax — backslash commands (``\\alpha``), dollar-sign delimiters
    (``$…$``), or braced sub/superscripts (``_{…}``, ``^{…}``).  Plain text
    with ordinary underscores (e.g. ``gate_voltage``) passes through unchanged.

    Handles:
    - Greek letters: ``\\alpha`` → α, ``\\Omega`` → Ω, etc.
    - Math symbols: ``\\hbar`` → ℏ, ``\\partial`` → ∂, ``\\infty`` → ∞, etc.
      Unknown commands are left unchanged.
    - Accents: ``\\hat{x}`` → x̂, ``\\bar{x}`` → x̅, ``\\vec{x}`` → x⃗, etc.
    - Font commands are stripped: ``\\mathrm{g}`` → ``g``
    - Subscripts: ``V_{gate}`` → ``V<sub>gate</sub>``
    - Superscripts: ``x^{2}`` → ``x<sup>2</sup>``
    - Fractions: ``\\frac{dI}{dV}`` → ``dI/dV``
    - Square root: ``\\sqrt{x}`` → ``√x``
    - Dollar-sign math delimiters are stripped: ``$...$`` → contents

    :param text: input string, possibly containing LaTeX notation.
    :returns: HTML string suitable for Qt ``setHtml()`` or pyqtgraph labels.
    """
    if not text:
        return text

    # Only enter the conversion pipeline when the string looks like LaTeX.
    if not _LATEX_INDICATOR.search(text):
        return text

    s = text

    # Convert \frac{a}{b} -> a/b
    s = re.sub(r'\\frac\{([^}]*)\}\{([^}]*)\}', r'\1/\2', s)

    # Convert \sqrt{x} -> √x
    s = re.sub(r'\\sqrt\{([^}]*)\}', '\u221a\\1', s)

    # Convert \hat{x} -> x̂, \bar{x} -> x̅, etc.
    s = _ACCENT_PATTERN.sub(lambda m: m[2] + _ACCENTS[m[1]], s)

    # Convert \mathrm{x} -> x, \text{x} -> x, etc.
    s = _FONT_PATTERN.sub(r'\1', s)

    # Only braced forms (_{...}, ^{...}) — bare underscores are left alone.
    s = re.sub(r'_\{([^}]*)\}', r'<sub>\1</sub>', s)
    s = re.sub(r'\^\{([^}]*)\}', r'<sup>\1</sup>', s)

    s = _SPACING_PATTERN.sub(lambda m: _SPACING[m[1]], s)
    s = _COMMAND_PATTERN.sub(lambda m: _SYMBOLS.get(m[1], m[0]), s)

    # Strip dollar-sign math delimiters last, so a command such as $\mu$V is
    # not merged with the following text into an unknown \muV.
    s = re.sub(r'\$([^$]*)\$', r'\1', s)

    return s
