# SPDX-License-Identifier: Apache-2.0

from __future__ import annotations

import unittest

from mesonbuild import mparser
from mesonbuild.ast.printer import AstPrinter
from mesonbuild.cargo.builder import Builder


class CargoBuilderTest(unittest.TestCase):

    """Check the Meson code that the nodes created by Builder stand for."""

    def setUp(self) -> None:
        self.build = Builder('Cargo.toml')

    def render(self, node: mparser.BaseNode) -> str:
        printer = AstPrinter()
        node.accept(printer)
        return ' '.join(printer.result.split())

    def test_nodes_keep_filename(self) -> None:
        self.assertEqual(self.build.string('a').filename, 'Cargo.toml')
        self.assertEqual(self.build.identifier('a').filename, 'Cargo.toml')

    def test_literals(self) -> None:
        self.assertEqual(self.build.string('a').value, 'a')
        self.assertEqual(self.build.number(0).value, 0)
        self.assertIs(self.build.bool(False).value, False)
        self.assertIs(self.build.bool(True).value, True)

    def test_string_is_not_unescaped(self) -> None:
        self.assertEqual(self.build.string(r'a\nb').value, r'a\nb')

    def test_array(self) -> None:
        node = self.build.array([self.build.string('a'), self.build.number(1)])
        self.assertEqual(self.render(node), "['a', 1]")
        self.assertEqual(self.render(self.build.array([])), '[]')

    def test_dict(self) -> None:
        node = self.build.dict({self.build.string('k'): self.build.string('v')})
        self.assertEqual([(k.value, v.value) for k, v in node.args.kwargs.items()], [('k', 'v')])

    def test_function_arguments(self) -> None:
        self.assertEqual(self.render(self.build.function('f')), 'f()')
        node = self.build.function('f', [self.build.string('a')], {'native': self.build.bool(True)})
        self.assertEqual(node.func_name.value, 'f')
        self.assertEqual([a.value for a in node.args.arguments], ['a'])
        self.assertEqual({k.value: v.value for k, v in node.args.kwargs.items()}, {'native': True})

    def test_method_arguments(self) -> None:
        node = self.build.method('get', self.build.identifier('obj'), [self.build.string('a')],
                                 {'kw': self.build.number(2)})
        self.assertEqual(node.source_object.value, 'obj')
        self.assertEqual(node.name.value, 'get')
        self.assertEqual([a.value for a in node.args.arguments], ['a'])
        self.assertEqual({k.value: v.value for k, v in node.args.kwargs.items()}, {'kw': 2})

    def test_operators_keep_operand_order(self) -> None:
        a = self.build.identifier('a')
        b = self.build.identifier('b')
        for name, expected in {
            'equal': 'a == b',
            'not_equal': 'a != b',
            'in_': 'a in b',
            'not_in': 'a not in b',
            'and_': 'a and b',
            'or_': 'a or b',
            'plus': 'a + b',
        }.items():
            with self.subTest(name):
                self.assertEqual(self.render(getattr(self.build, name)(a, b)), expected)

    def test_assignments(self) -> None:
        value = self.build.number(1)
        self.assertEqual(self.render(self.build.assign(value, 'x')), 'x = 1')
        self.assertEqual(self.render(self.build.plusassign(value, 'x')), 'x += 1')

    def test_foreach_has_one_comma_less_than_variables(self) -> None:
        block = self.build.block([])
        for names in (['v'], ['k', 'v']):
            with self.subTest(names):
                node = self.build.foreach(names, self.build.identifier('items'), block)
                self.assertEqual([v.value for v in node.varnames], names)
                self.assertEqual(len(node.commas), len(names) - 1)
                self.assertIs(node.block, block)
