"""Comparação textual da tabela sem alterar os valores originais exibidos."""
import math
import operator
import unicodedata


def normalized_text(value):
    text = '' if value is None else str(value)
    return ''.join(char for char in unicodedata.normalize('NFD', text.casefold())
                   if not unicodedata.combining(char))


def filter_table_rows(rows, expression, query=''):
    if not query.strip():
        return list(rows)
    if not expression:
        return []

    def operand(node, row):
        if node.get('type') != 'expression':
            raise ValueError('Operando inválido')
        if node.get('subType') == 'field':
            return row.get(node.get('value'))
        if node.get('subType') == 'value':
            return node.get('value')
        raise ValueError('Operando desconhecido')

    comparisons = {'=': operator.eq, '!=': operator.ne, '>': operator.gt,
                   '>=': operator.ge, '<': operator.lt, '<=': operator.le}
    aliases = {'eq':'=', 'ne':'!=', 'gt':'>', 'ge':'>=', 'lt':'<', 'le':'<='}

    def matches(node, row):
        kind, op = node.get('type'), node.get('subType')
        if kind == 'open-block':
            return matches(node['block'], row)
        if kind == 'logical-operator':
            if op == '&&': return matches(node['left'], row) and matches(node['right'], row)
            if op == '||': return matches(node['left'], row) or matches(node['right'], row)
            raise ValueError('Condição desconhecida')
        if kind != 'relational-operator':
            raise ValueError('Condição inválida')
        if op and op[:1] in ('i','s'):
            op = op[1:] if op[1:] in {*comparisons, *aliases, 'contains', 'datestartswith'} else op
        op = aliases.get(op, op)
        left, right = operand(node['left'], row), operand(node['right'], row)
        if op == 'contains': return normalized_text(right) in normalized_text(left)
        if op == 'datestartswith': return normalized_text(left).startswith(normalized_text(right))
        if op not in comparisons:
            raise ValueError('Operador desconhecido')
        # Quantidades continuam sendo comparadas como números, não como texto.
        if isinstance(left, (int, float)) and not isinstance(left, bool):
            try:
                right = float(right)
                if not math.isfinite(right): return False
            except (TypeError, ValueError):
                return op == '!='
        else:
            left, right = normalized_text(left), normalized_text(right)
        return comparisons[op](left, right)

    try:
        return [row for row in rows if matches(expression, row)]
    except (KeyError, TypeError, ValueError):
        return []
