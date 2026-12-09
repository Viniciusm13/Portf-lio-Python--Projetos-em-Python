"""Catálogos imutáveis: coordenadas exatas via HTTP uma vez, recortes por ID.

Nenhuma simplificação, quantização ou modificação de geometria ocorre aqui.
"""
from collections import OrderedDict
from hashlib import sha256
import json
from threading import RLock
from uuid import uuid4
from flask import Response, abort, request


class CatalogEntry:
    def __init__(self, url, payload, raw):
        self.url, self.payload, self.raw = url, payload, raw
        self.features = payload.get('features', [])
        self.by_id = {feature['id']:feature for feature in self.features}

    def selected(self, ids=None, visible_directions=None):
        allowed = None if ids is None else set(ids)
        visible = None if visible_directions is None else set(visible_directions)
        return [feature for feature in self.features
                if (allowed is None or feature['id'] in allowed)
                and (visible is None or feature.get('colorKey') in visible)]

    def recut(self, ids=None, visible_directions=None, **metadata):
        features = self.selected(ids, visible_directions)
        result = {key:value for key,value in self.payload.items() if key!='features'}
        result.update(metadata)
        result.update(catalog=self.url, featureIds=[feature['id'] for feature in features],
                      featureCount=len(features))
        return result


class MapCatalog:
    """Catálogo por aplicação, com invalidação explícita por versão do pacote."""
    def __init__(self, app, max_entries=9):
        self.prefix = app.config.requests_pathname_prefix+'_map_catalog/'
        self.max_entries = max_entries
        self.entries, self.versions = OrderedDict(), OrderedDict()
        self.lock = RLock()
        app.server.add_url_rule(self.prefix+'<key>.json', 'rota_map_catalog_'+uuid4().hex,
                                self.serve, methods=['GET','HEAD'])

    def publish(self, payload, version):
        """O chamador só precisa montar o payload quando a versão ainda não existe."""
        with self.lock:
            entry = self.get(version)
            if entry is not None: return entry
            raw = json.dumps(payload,ensure_ascii=False,allow_nan=False,separators=(',',':')).encode('utf-8')
            key = sha256(raw).hexdigest()
            entry = self.entries.get(key) or CatalogEntry(self.prefix+key+'.json',payload,raw)
            self.entries[key] = entry
            self.entries.move_to_end(key)
            self.versions[version] = key
            self.versions.move_to_end(version)
            while len(self.versions)>self.max_entries: self.versions.popitem(last=False)
            while len(self.entries)>self.max_entries:
                old,_ = self.entries.popitem(last=False)
                self.versions = OrderedDict((v,k) for v,k in self.versions.items() if k!=old)
            return entry

    def get(self, version):
        with self.lock:
            key = self.versions.get(version)
            entry = self.entries.get(key)
            if entry is not None:
                self.entries.move_to_end(key)
                self.versions.move_to_end(version)
            return entry

    def get_or_publish(self, version, factory):
        with self.lock:
            return self.get(version) or self.publish(factory(),version)

    def serve(self, key):
        with self.lock:
            entry = self.entries.get(key)
            if entry is None: abort(404)
            self.entries.move_to_end(key)
        response = Response(entry.raw,mimetype='application/json')
        response.set_etag(key)
        response.cache_control.private = True
        response.cache_control.max_age = 31536000
        response.cache_control.immutable = True
        return response.make_conditional(request)

    def resolve(self, transport):
        """Expansão de referência para auditoria e testes, sem alterar o catálogo."""
        if not transport or not transport.get('catalog'): return transport
        key = transport['catalog'].rsplit('/',1)[-1].removesuffix('.json')
        with self.lock:
            entry = self.entries[key]
            features = [entry.by_id[key] for key in transport.get('featureIds',[])]
        result = {key:value for key,value in transport.items()
                  if key not in ('catalog','featureIds','featureCount')}
        result['features'] = features
        return result
