"""Aba KML, com o padrão compartilhado das análises por fonte."""
from .source_page import create_source_app, FILTER_OPTIONS, FILTER_KEYS, CARDS, QUICK, COMPARISON_BARS, percentage
from .kml_demo import demo_kml_inventory


def create_kml_app(server, records=None):
    app=create_source_app(server,demo_kml_inventory() if records is None else records,page='kml')
    app._kml_records=app._feature_records
    return app
