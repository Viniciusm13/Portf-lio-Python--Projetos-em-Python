"""Estado selecionado dos indicadores, derivado dos filtros efetivamente aplicados."""
from dash import Input, Output
from .central_layout import find


def toggle_card_filters(applied, rule):
    """Toggle only this card's fields; keep searches and unrelated filters."""
    active = bool(rule) and all(applied.get(field) == value for field, value in rule.items())
    return {**applied, **{field: 'all' if active else value for field, value in rule.items()}}


def register_card_selection(app, conditions):
    app._card_filter_conditions = conditions
    fields = list(dict.fromkeys(field for rule in conditions.values() for field in rule))
    for identifier in conditions:
        control = find(app.layout, id=identifier)
        control.className = (getattr(control, 'className', '') + ' card-filter-control').strip()
        control.type = 'button'
        setattr(control, 'aria-pressed', 'false')

    @app.callback(*[Output(identifier, 'aria-pressed') for identifier in conditions],
                  *[Input('line-'+field, 'value') for field in fields])
    def selected_cards(*values):
        applied = dict(zip(fields, values))
        return [str(bool(rule) and all(applied.get(field) == value for field, value in rule.items())).lower()
                for rule in conditions.values()]
