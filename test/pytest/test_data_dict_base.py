import numpy as np
import pytest

from plottr.data.datadict import (
    DataDict,
    DataDictBase,
    combine_datadicts,
    datadict_to_meshgrid,
    datasets_are_equal,
    str2dd,
)


def test_get_data():
    """Test basic accessing of data."""

    dd = DataDictBase(
        x={'values': [1, 2, 3]},
        y={'values': [1, 2, 3], 'axes': ['x']},
        a={'values': [4, 5, 6], 'axes': []},
        b={'values': [5, 6, 7], 'axes': []},
        c={'values': [6, 7, 8], 'axes': ['b', 'a']},
    )

    assert set(dd.dependents()) == {'y', 'c'}
    assert set(dd.axes()) == {'a', 'b', 'x'}
    assert dd.axes('c') == ['b', 'a']
    assert dd.data_vals('c') == [6, 7, 8]


def test_meta():
    """Test accessing meta information."""

    dd = DataDict(
        x={
            'values': [1, 2, 3],
            '__meta1__': 'abc',
            '__meta2__': 'def',
        },
        y={
            'values': [1, 2, 3],
            'axes': ['x'],
            '__meta3__': '123',
            '__meta4__': None,
        },
        __info__=lambda x: 0,
        __more_info__=object,
    )
    dd['__1234!__'] = '```'
    dd.add_meta('###', 3e-12)
    dd.add_meta('@^&', 0, data='x')

    assert dd.validate()

    global_meta = {k: v for k, v in dd.meta_items()}
    for k in ['info', 'more_info', '1234!', '###']:
        assert f'__{k}__' in dd
        assert k in global_meta

    assert dd.meta_val('more_info') == object
    assert dd.meta_val('info')(1) == 0
    assert dd.meta_val('@^&', 'x') == 0

    assert dd.has_meta('meta1')
    assert dd.has_meta('meta3')

    for k in ['meta1', 'meta2', '@^&']:
        assert dd.meta_val(k, data='x') == dd['x'][f'__{k}__']
        assert f'__{k}__' in dd['x']
        assert k in [n for n, _ in dd.meta_items('x')]

    # test stripping of meta information

    # test stripping specific data field

    dd.clear_meta('x')
    assert dd.validate()
    x_nmeta = 0
    for k in dd['x']:
        if k[:2] == '__' and k[-2:] == '__':
            x_nmeta += 1
    assert x_nmeta == 0

    dd.clear_meta()
    assert dd.validate()

    nmeta = 0
    for k in dd:
        if k[:2] == '__' and k[-2:] == '__':
            nmeta += 1
    assert nmeta == 0

    for d, v in dd.data_items():
        for k in dd[d]:
            if k[:2] == '__' and k[-2:] == '__':
                nmeta += 1
        assert nmeta == 0

#
# def test_extract():
#     """Test extraction of data fields."""


def test_structure():
    """Test if structure is reported correctly."""

    dd = DataDictBase(
        x={'values': [1, 2, 3, 1]},
        y={'values': [1, 2, 3, 1]},
        z={'values': [0, 0, 0, 0], 'axes': ['x', 'y']},
        __info__='some info',
    )

    dd2 = DataDictBase(
        x={'values': [2, 3, 4]},
        y={'values': [10, 20, 30]},
        z={'values': [-1, -3, -5], 'axes': ['x', 'y']},
        __otherinfo__=0,
    )

    assert dd.structure().dependents() == ['z']
    assert dd.structure().axes('z') == ['x', 'y']

    assert dd.structure(include_meta=False) == \
           dd2.structure(include_meta=False)

    assert dd.structure(include_meta=True) != \
           dd2.structure(include_meta=True)

    assert DataDictBase.same_structure(dd, dd2)


def test_validation():
    """Test if validation is working."""

    with pytest.raises(ValueError):
        dd = DataDict(
            y={'values': [0], 'axes': ['x']}
        )
        dd.validate()

    dd = DataDict(
        x={'values': [0]},
        y={'values': [0], 'axes': ['x']},
    )
    assert dd.validate()


def test_sanitizing():
    """Test cleaning up of datasets."""
    dd = DataDictBase(
        x={'values': [0]},
        y={'values': [0]},
        z={'values': [0], 'axes': ['y']},
    )

    dd = dd.sanitize()
    assert dd.axes() == ['y']
    assert dd.dependents() == ['z']
    assert dd.validate()


def test_reorder():
    """Test reordering and transposing axes."""
    dd = DataDictBase(
        a={'values': [4, 5, 6], 'axes': []},
        b={'values': [5, 6, 7], 'axes': []},
        c={'values': [6, 7, 8], 'axes': []},
        d={'values': [0, 0, 0], 'axes': ['a', 'b', 'c']}
    )

    assert dd.axes('d') == ['a', 'b', 'c']

    dd = dd.reorder_axes('d', b=0, a=1, c=2)
    assert dd.axes('d') == ['b', 'a', 'c']

    dd = dd.reorder_axes(c=0)
    assert dd.axes('d') == ['c', 'b', 'a']


def test_shapes():
    """Test correct retrieval of shapes, incl nested shapes."""

    dd = DataDict(
        x={
            'values': [1, 2, 3],
        },
        y={
            'values': [1, 2, 3],
            'axes': ['x'],
        },
        z={
            'values': [[0, 0], [1, 1], [2, 2]],
            'axes': ['x'],
        },
    )

    assert dd.validate()

    shapes = dd.shapes()
    assert shapes['x'] == (3,)
    assert shapes['y'] == (3,)
    assert shapes['z'] == (3, 2)


def test_combine_ddicts():
    """test the datadict combination function"""

    # first case: two ddicts with different independents and shared axes.
    # should work. probably the most common use case.
    dd1 = DataDict(
        x={
            'values': np.array([1, 2, 3]),
        },
        y={
            'values': np.array([1, 2, 3]),
        },
        z1={
            'values': np.array([1, 2, 3]),
            'axes': ['x', 'y'],
        }
    )
    dd1.validate()

    dd2 = DataDict(
        x={
            'values': np.array([1, 2, 3]),
        },
        y={
            'values': np.array([1, 2, 3]),
        },
        z2={
            'values': np.array([3, 2, 1]),
            'axes': ['x', 'y'],
        }
    )
    dd2.validate()

    combined_dd = combine_datadicts(dd1, dd2)
    expected_dd = DataDict(
        x={
            'values': np.array([1, 2, 3]),
        },
        y={
            'values': np.array([1, 2, 3]),
        },
        z1={
            'values': np.array([1, 2, 3]),
            'axes': ['x', 'y'],
        },
        z2={
            'values': np.array([3, 2, 1]),
            'axes': ['x', 'y'],
        },
    )
    expected_dd.validate()
    assert combined_dd == expected_dd

    # second case: two ddicts with a conflict in an axis
    dd1 = DataDict(
        x={
            'values': np.array([1, 2, 3]),
        },
        y={
            'values': np.array([1, 2, 3]),
        },
        z1={
            'values': np.array([1, 2, 3]),
            'axes': ['x', 'y'],
        }
    )
    dd1.validate()

    dd2 = DataDict(
        x={
            'values': np.array([1, 2, 4]),
        },
        y={
            'values': np.array([1, 2, 3]),
        },
        z2={
            'values': np.array([3, 2, 1]),
            'axes': ['x', 'y'],
        }
    )
    dd2.validate()

    combined_dd = combine_datadicts(dd1, dd2)
    expected_dd = DataDict(
        x={
            'values': np.array([1, 2, 3]),
        },
        y={
            'values': np.array([1, 2, 3]),
        },
        z1={
            'values': np.array([1, 2, 3]),
            'axes': ['x', 'y'],
        },
        x_0={
            'values': np.array([1, 2, 4]),
        },
        z2={
            'values': np.array([3, 2, 1]),
            'axes': ['x_0', 'y'],
        }
    )
    expected_dd.validate()
    assert combined_dd == expected_dd

    # third case: rename a dependent only
    x = np.array([1, 2, 3])
    y = np.array([1, 2, 3])
    z = np.arange(3)
    dd1 = DataDict(x={'values': x},
                   y={'values': y},
                   z={'values': z, 'axes': ['x', 'y']})
    dd1.validate()
    dd2 = dd1.copy()
    dd2['z']['values'] = z[::-1]
    dd2.validate()

    combined_dd = combine_datadicts(dd1, dd2)
    expected_dd = DataDict(x={'values': x},
                           y={'values': y},
                           z={'values': z, 'axes': ['x', 'y']},
                           z_0={'values': z[::-1], 'axes': ['x', 'y']})
    assert combined_dd == expected_dd


def test_creation_from_string():
    """Test simplified datadict generation"""
    str_ok_1 = "z(x,y)"
    dd = str2dd(str_ok_1)
    assert dd.validate()
    assert set(dd.keys()) == {'x', 'y', 'z'}
    assert dd.axes('z') == ['x', 'y']
    assert dd.axes('x') == []

    str_ok_2 = "z1[V](x, y); z2[A](y, x); x[mT]"
    dd = str2dd(str_ok_2)
    assert dd.validate()
    assert set(dd.dependents()) == {'z1', 'z2'}
    assert dd['z1']['unit'] == 'V'
    assert dd['x']['unit'] == 'mT'

    # conflicting units -- should raise ValueError
    str_notok = "z[V](x[A], y[T]); x[mA]; y[T]"
    with pytest.raises(ValueError):
        dd = str2dd(str_notok)

    # cascaded dependency -- should raise ValueError
    str_notok = "z(x, y); x(y)"
    with pytest.raises(ValueError):
        dd = str2dd(str_notok)

    # no error raised, but x(a) is not recognized as valid dependency
    str_notok = "z(x(a))"
    dd = str2dd(str_notok)
    assert dd.validate()
    assert dd.dependents() == []
    assert dd.axes() == []
    assert 'z' in dd


def test_equality():
    """test whether direct comparison of datasets is working."""
    dd1 = DataDict(
        x={'values': np.arange(5), 'unit': 'A'},
        y={'values': np.arange(5)**2, 'axes': ['x']},
    )
    assert dd1.validate()
    dd1.add_meta('some_info', 'some_value')
    dd2 = dd1.copy()
    assert datasets_are_equal(dd1, dd2)
    assert dd1 == dd2

    dd2 = dd1.copy()
    dd2.delete_meta('some_info')
    assert not datasets_are_equal(dd1, dd2)
    assert dd1 != dd2
    assert datasets_are_equal(dd1, dd2, ignore_meta=True)

    dd2 = dd1.copy()
    dd2['x']['unit'] = 'B'
    assert not datasets_are_equal(dd1, dd2)

    dd2 = dd1.copy()
    dd2['y']['values'][-1] -= 1
    assert not datasets_are_equal(dd1, dd2)

    dd2 = DataDictBase(**dd1)
    assert not datasets_are_equal(dd1, dd2)

    dd2 = datadict_to_meshgrid(dd1)
    assert not datasets_are_equal(dd1, dd2)

    dd2 = dd1.copy()
    dd2['w'] = {'values': np.arange(5), 'unit': 'C'}
    dd2['y']['axes'] = ['w', 'x']
    assert not datasets_are_equal(dd1, dd2)

    assert dd1 != 'abc'


