"""Tests for plottr.utils.latex — LaTeX to HTML conversion."""
from hypothesis import given, settings
from hypothesis import strategies as st

from plottr.utils.latex import latex_to_html


class TestGreekLetters:
    def test_alpha(self):
        assert latex_to_html(r'\alpha') == '\u03b1'

    def test_beta(self):
        assert latex_to_html(r'\beta') == '\u03b2'

    def test_gamma(self):
        assert latex_to_html(r'\gamma') == '\u03b3'

    def test_omega_upper(self):
        assert latex_to_html(r'\Omega') == '\u03a9'

    def test_mu(self):
        assert latex_to_html(r'\mu') == '\u03bc'

    def test_pi(self):
        assert latex_to_html(r'\pi') == '\u03c0'


class TestMathSymbols:
    def test_hbar(self):
        assert latex_to_html(r'\hbar') == '\u210f'

    def test_partial(self):
        assert latex_to_html(r'\partial') == '\u2202'

    def test_infty(self):
        assert latex_to_html(r'\infty') == '\u221e'

    def test_int(self):
        assert latex_to_html(r'\int') == '\u222b'

    def test_sum(self):
        assert latex_to_html(r'\sum') == '\u2211'

    def test_whole_command_names_only(self):
        """Commands sharing a prefix with another symbol are not split."""
        assert latex_to_html(r'\omicron') == '\u03bf'
        assert latex_to_html(r'\left( x \right)') == '( x )'

    def test_unknown_command_unchanged(self):
        assert latex_to_html(r'\unknowncmd x') == r'\unknowncmd x'


class TestAccentsAndFonts:
    def test_hat(self):
        assert latex_to_html(r'\hat{x}') == 'x\u0302'

    def test_accent_on_symbol(self):
        assert latex_to_html(r'\vec{\mu}') == '\u03bc\u20d7'

    def test_mathrm_subscript(self):
        assert latex_to_html(r'$V_{\mathrm{g}}$') == 'V<sub>g</sub>'


class TestSubscripts:
    def test_braced_text(self):
        assert latex_to_html(r'V_{gate}') == 'V<sub>gate</sub>'

    def test_braced_numbers(self):
        assert latex_to_html(r'g_{11}') == 'g<sub>11</sub>'

    def test_braced_multi(self):
        assert latex_to_html(r'I_{DS}') == 'I<sub>DS</sub>'

    def test_mixed(self):
        result = latex_to_html(r'V_{SD}')
        assert '<sub>' in result
        assert 'SD' in result


class TestSuperscripts:
    def test_braced(self):
        assert latex_to_html(r'x^{2}') == 'x<sup>2</sup>'

    def test_braced_text(self):
        result = latex_to_html(r'e^{i\pi}')
        assert '<sup>' in result
        assert '\u03c0' in result


class TestFractions:
    def test_simple(self):
        assert latex_to_html(r'\frac{dI}{dV}') == 'dI/dV'

    def test_with_symbols(self):
        result = latex_to_html(r'\frac{\partial I}{\partial V}')
        assert 'I' in result and 'V' in result and '/' in result


class TestSqrt:
    def test_simple(self):
        result = latex_to_html(r'\sqrt{x}')
        assert result == '\u221ax'


class TestDollarDelimiters:
    def test_stripped(self):
        result = latex_to_html(r'$\alpha$')
        assert result == '\u03b1'

    def test_inline(self):
        result = latex_to_html(r'Signal ($\mu$V)')
        assert '\u03bc' in result
        assert '$' not in result


class TestPassthrough:
    def test_plain_text(self):
        assert latex_to_html('voltage') == 'voltage'

    def test_empty(self):
        assert latex_to_html('') == ''

    def test_units(self):
        assert latex_to_html('mV') == 'mV'

    def test_with_parens(self):
        assert latex_to_html('amplitude (V)') == 'amplitude (V)'

    def test_plain_underscore(self):
        """Plain underscores (no braces) should NOT become subscripts."""
        assert latex_to_html('gate_voltage') == 'gate_voltage'

    def test_multiple_underscores(self):
        assert latex_to_html('my_long_variable_name') == 'my_long_variable_name'

    def test_snake_case_with_numbers(self):
        assert latex_to_html('channel_1_amplitude') == 'channel_1_amplitude'

    def test_plain_caret(self):
        """Plain carets (no braces) in non-LaTeX strings pass through."""
        assert latex_to_html('x^2') == 'x^2'

    def test_plain_underscore_single(self):
        assert latex_to_html('x_0') == 'x_0'

    def test_plain_underscore_in_latex_label(self):
        """Bare underscores survive even when the label contains LaTeX."""
        assert latex_to_html(r'$\alpha$ gate_voltage (V)') == '\u03b1 gate_voltage (V)'


class TestRealWorldLabels:
    """Labels commonly seen in quantum physics experiments."""

    def test_conductance(self):
        result = latex_to_html(r'g_{11}')
        assert '<sub>' in result and '11' in result

    def test_gate_voltage(self):
        result = latex_to_html(r'V_{gate}')
        assert 'gate' in result
        assert '<sub>' in result

    def test_bias_voltage(self):
        result = latex_to_html(r'V_{SD}')
        assert 'SD' in result

    def test_differential_conductance(self):
        result = latex_to_html(r'$\frac{dI}{dV}$')
        assert 'dI/dV' in result

    def test_magnetic_field(self):
        result = latex_to_html(r'B_{field} (T)')
        assert '<sub>' in result
        assert '(T)' in result


class TestHypothesis:
    @given(st.text(min_size=0, max_size=100))
    @settings(max_examples=200)
    def test_never_crashes(self, text):
        """latex_to_html should never raise on any input."""
        result = latex_to_html(text)
        assert isinstance(result, str)

    @given(st.text(alphabet='abcdefghijklmnopqrstuvwxyz0123456789 .,()',
                   min_size=0, max_size=50))
    @settings(max_examples=100)
    def test_plain_text_passthrough(self, text):
        """Text without LaTeX indicators should pass through unchanged."""
        result = latex_to_html(text)
        # Without backslash-letter, $, _{, or ^{, text is returned as-is.
        assert result == text
