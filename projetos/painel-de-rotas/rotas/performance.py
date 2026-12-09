"""Transporte comprimido sem alterar dados, geometrias ou dependências do app."""
import gzip
from collections import OrderedDict
from threading import Lock
from flask import request


def install_response_compression(server):
    if server.config.get('ROTAS_COMPRESSION'):
        return
    server.config['ROTAS_COMPRESSION'] = True
    cache, lock = OrderedDict(), Lock()
    compressible = {'application/json', 'application/geo+json', 'application/javascript',
                    'text/javascript', 'text/css', 'text/html', 'image/svg+xml'}

    @server.after_request
    def compress_response(response):
        # Python/macOS can classify .geojson as octet-stream. Only correct
        # actual static asset responses; arbitrary binary downloads stay intact.
        geojson_asset = request.path.startswith('/assets/') and request.path.lower().endswith('.geojson') and response.get_etag()[0]
        if geojson_asset:
            if response.mimetype == 'application/octet-stream':
                response.mimetype = 'application/geo+json'
            response.vary.add('Accept-Encoding')
        if response.status_code != 200 or response.mimetype not in compressible or response.headers.get('Content-Encoding'):
            return response
        response.vary.add('Accept-Encoding')
        if request.method == 'HEAD' or request.accept_encodings['gzip'] <= 0:
            return response
        response.direct_passthrough = False
        raw = response.get_data()
        if len(raw) < 1024:
            return response
        etag = response.get_etag()[0]
        key = (request.path, etag) if request.method == 'GET' and etag else None
        packed = None
        if key:
            with lock:
                packed = cache.get(key)
                if packed is not None: cache.move_to_end(key)
        if packed is None:
            packed = gzip.compress(raw, compresslevel=3, mtime=0)
            if len(packed) >= len(raw): return response
            if key:
                with lock:
                    cache[key] = packed
                    while len(cache) > 24: cache.popitem(last=False)
        response.set_data(packed)
        response.headers['Content-Encoding'] = 'gzip'
        if etag: response.set_etag(etag, weak=True)
        return response
