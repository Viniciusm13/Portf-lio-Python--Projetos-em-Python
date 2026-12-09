"""Aba Modelo: a mesma análise por linhas e feições da aba KML."""
from .source_page import create_source_app, FILTER_KEYS as SOURCE_FILTER_KEYS, CARDS, QUICK
from .model_demo import demo_model_inventory
from .model import analysis_features

FILTER_KEYS=[*SOURCE_FILTER_KEYS,'operation']


def create_model_app(server, records=None):
    records=demo_model_inventory() if records is None else records
    app=create_source_app(server,analysis_features(records),page='model')
    app._model_records=records
    return app
