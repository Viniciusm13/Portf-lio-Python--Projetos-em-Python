"""Leitura conservadora: nenhuma deduplicação, regra GIS ou KM recalculado.

Os IDs de interface são posições no arquivo e nunca substituem IDs de negócio.
Configuração explícita evita adivinhar semântica do pacote ainda não recebido.
"""
from __future__ import annotations

import copy
import csv
import hashlib
import io
import json
import math
import zipfile
from collections import Counter
from pathlib import Path, PurePosixPath

FIELDS = ('linha_id', 'linha_sentido', 'sentido', 'fonte', 'operacao', 'km', 'cobertura', 'network_analyst')
MAX_BYTES = 100 * 1024 * 1024


class DataError(ValueError):
    pass


def decode(raw):
    try:
        return raw.decode('utf-8-sig')
    except UnicodeDecodeError:
        return raw.decode('cp1252')


def read_csv(raw):
    text = decode(raw)
    try:
        dialect = csv.Sniffer().sniff(text[:8192], delimiters=';,\t')
    except csv.Error:
        try:
            dialect = csv.Sniffer().sniff(text.splitlines()[0], delimiters=';,\t')
        except (csv.Error, IndexError):
            dialect = csv.excel
    reader = csv.DictReader(io.StringIO(text), dialect=dialect)
    if not reader.fieldnames or len(set(reader.fieldnames)) != len(reader.fieldnames):
        raise DataError('CSV sem cabeçalho ou com colunas repetidas.')
    rows = list(reader)
    if any(None in row or any(v is None for v in row.values()) for row in rows):
        raise DataError('CSV possui linhas com número de colunas diferente do cabeçalho.')
    return rows


def strict_json(raw):
    def reject(value):
        raise DataError('JSON contém número não finito: ' + value)
    try:
        return json.loads(decode(raw), parse_constant=reject)
    except (ValueError, UnicodeError) as exc:
        raise DataError('Arquivo JSON inválido: ' + str(exc)) from exc


def value_text(value):
    if value is None:
        return ''
    if isinstance(value, (dict, list)):
        return json.dumps(value, ensure_ascii=False, separators=(',', ':'))
    return str(value)


def km_number(value, decimal='.'):
    if value is None or isinstance(value, bool):
        return None
    if isinstance(value, str):
        value = value.strip()
        if decimal == ',':
            value = value.replace('.', '').replace(',', '.')
    try:
        result = float(value)
        return result if math.isfinite(result) and result >= 0 else None
    except (TypeError, ValueError):
        return None


def validate_geometry(geometry):
    """Return whether a route can be drawn; reject projected/invalid coordinates."""
    if geometry is None:
        return False
    if not isinstance(geometry, dict):
        raise DataError('Geometria precisa ser um objeto GeoJSON ou null.')
    kind = geometry.get('type')
    if kind not in ('LineString', 'MultiLineString'):
        return False
    paths = [geometry.get('coordinates')] if kind == 'LineString' else geometry.get('coordinates')
    if not isinstance(paths, list) or not paths:
        return False
    for path in paths:
        if not isinstance(path, list) or len(path) < 2:
            return False
        for position in path:
            if not isinstance(position, list) or len(position) < 2:
                raise DataError('Coordenada incompleta em uma rota.')
            if any(isinstance(n, bool) or not isinstance(n, (float, int)) or not math.isfinite(n) for n in position):
                raise DataError('Coordenadas devem ser números finitos.')
            if not (-180 <= position[0] <= 180 and -90 <= position[1] <= 90):
                raise DataError('Coordenadas fora de longitude/latitude. Exporte o GeoJSON em EPSG:4326 na preparação.')
    return True


def build_dataset(collection, name, config=None, tables=None, demo=False):
    config, tables = config or {}, tables or {}
    if not isinstance(config, dict):
        raise DataError('dashboard_config.json deve conter um objeto.')
    if not isinstance(collection, dict) or collection.get('type') != 'FeatureCollection' or not isinstance(collection.get('features'), list):
        raise DataError('O arquivo deve ser uma FeatureCollection GeoJSON.')
    demo = demo or collection.get('rota_demo') is True
    crs = collection.get('crs')
    if crs:
        crs_name = str(crs.get('properties', {}).get('name', '')).upper() if isinstance(crs, dict) else ''
        if not (crs_name.endswith('4326') or crs_name.endswith('CRS84')):
            raise DataError('CRS não suportado. Prepare o GeoJSON em EPSG:4326 antes de importar.')
    fields = dict(zip(FIELDS, FIELDS))
    configured = config.get('fields', {})
    if not isinstance(configured, dict) or any(k not in FIELDS or not isinstance(v, str) for k, v in configured.items()):
        raise DataError('Mapeamento fields inválido.')
    fields.update(configured)
    decimal = config.get('decimal_separator', '.')
    if decimal not in ('.', ','):
        raise DataError('decimal_separator deve ser ponto ou vírgula.')
    digest = hashlib.sha256(json.dumps(collection, sort_keys=True, ensure_ascii=False).encode()).hexdigest()[:12]
    all_props, rows, drawable = set(), [], 0
    join = config.get('join')
    index = {}
    if join:
        if not isinstance(join, dict) or not all(isinstance(join.get(k), str) for k in ('table', 'feature_key', 'table_key')):
            raise DataError('join precisa de table, feature_key e table_key.')
        if join['table'] not in tables:
            raise DataError('A tabela configurada para associação não foi encontrada.')
        for record in tables[join['table']]:
            key = value_text(record.get(join['table_key']))
            if not key or key in index:
                raise DataError('A chave da tabela associada está vazia ou repetida; associação ambígua recusada.')
            index[key] = record
    unmatched = 0
    for i, feature in enumerate(collection['features']):
        if not isinstance(feature, dict) or feature.get('type') != 'Feature':
            raise DataError('Item inválido na coleção de feições.')
        props = feature.get('properties')
        if props is None:
            props = {}
        if not isinstance(props, dict):
            raise DataError('Properties de uma feição deve ser um objeto ou null.')
        all_props.update(props)
        view = dict(props)
        if join:
            key = value_text(props.get(join['feature_key']))
            extra = index.get(key)
            if extra is None:
                unmatched += 1
            else:
                for k, v in extra.items():
                    if k in view and value_text(view[k]) != value_text(v):
                        raise DataError('Valores conflitantes na associação da coluna ' + k + '. Nenhum valor foi substituído.')
                    view.setdefault(k, v)
        draw = validate_geometry(feature.get('geometry'))
        drawable += int(draw)
        row = {k: value_text(view.get(v)) for k, v in fields.items()}
        row.update(id=f'{digest}:{i}', index=i, drawable=draw,
                   km_value=km_number(view.get(fields['km']), decimal), properties=view)
        rows.append(row)
    present = set(all_props)
    if join:
        for record in index.values():
            present.update(record)
    notes = []
    missing = [k for k, v in fields.items() if v not in present]
    if missing:
        notes.append('Campos não encontrados: ' + ', '.join(missing) + '. Ajuste o mapeamento do pacote.')
    if len(rows) != drawable:
        notes.append(f'{len(rows) - drawable} feições sem geometria de rota exibível; mantidas na tabela e nas exportações.')
    if unmatched:
        notes.append(f'{unmatched} feições sem correspondência na associação configurada.')
    return dict(name=name, demo=demo, fingerprint=digest, collection=collection, rows=rows,
                fields=fields, decimal=decimal, notes=notes,
                tables={name: len(records) for name, records in tables.items()},
                status='Demonstração' if demo else 'Dados importados • regras ainda não auditadas')


def package_files(files, name):
    """Read known data files only. Python scripts in a ZIP are never executed."""
    manifests = [p for p in files if PurePosixPath(p).name == 'dashboard_config.json']
    if len(manifests) > 1:
        raise DataError('Há mais de um dashboard_config.json no pacote.')
    config = strict_json(files[manifests[0]]) if manifests else {}
    if not isinstance(config, dict):
        raise DataError('Configuração inválida.')
    base = str(PurePosixPath(manifests[0]).parent) if manifests else '.'
    def resolve(relative):
        if not isinstance(relative, str) or PurePosixPath(relative).is_absolute() or '..' in PurePosixPath(relative).parts:
            raise DataError('Use caminhos relativos dentro do pacote.')
        return str(PurePosixPath(base) / relative)
    if config.get('geojson'):
        geo = resolve(config['geojson'])
        if geo not in files:
            raise DataError('GeoJSON configurado não encontrado.')
    else:
        choices = [p for p in files if PurePosixPath(p).name == 'rotas_dashboard.geojson']
        if not choices:
            choices = [p for p in files if p.lower().endswith('.geojson')]
        if len(choices) != 1:
            raise DataError('Informe o GeoJSON da camada final em dashboard_config.json; o pacote possui zero ou vários candidatos.')
        geo = choices[0]
    tables = {}
    for stem in ('base_linhas', 'base_sentidos', 'base_rotas'):
        options = [p for p in files if PurePosixPath(p).name == stem + '.csv']
        if len(options) > 1:
            raise DataError('Tabela repetida no pacote: ' + stem)
        if options:
            tables[stem] = read_csv(files[options[0]])
    return build_dataset(strict_json(files[geo]), name, config, tables)


def load_upload(raw, filename):
    if len(raw) > MAX_BYTES:
        raise DataError('O limite de importação é 100 MB. Use a pasta local para bases maiores.')
    if filename.lower().endswith('.zip'):
        try:
            with zipfile.ZipFile(io.BytesIO(raw)) as archive:
                entries = [i for i in archive.infolist() if not i.is_dir() and not i.filename.startswith('__MACOSX/')]
                if len(entries) > 2000 or sum(i.file_size for i in entries) > MAX_BYTES:
                    raise DataError('O pacote excede 100 MB descompactados ou 2.000 arquivos.')
                paths = [PurePosixPath(i.filename) for i in entries]
                if any(p.is_absolute() or '..' in p.parts for p in paths):
                    raise DataError('O pacote contém caminhos inválidos.')
                if len(set(map(str, paths))) != len(paths):
                    raise DataError('O pacote contém caminhos repetidos.')
                files = {str(p): archive.read(i) for p, i in zip(paths, entries)
                         if p.suffix.lower() in ('.geojson', '.csv') or p.name == 'dashboard_config.json'}
                return package_files(files, filename)
        except (zipfile.BadZipFile, RuntimeError, OSError) as exc:
            raise DataError('ZIP inválido ou protegido por senha.') from exc
    if not filename.lower().endswith(('.geojson', '.json')):
        raise DataError('Importe um GeoJSON ou um ZIP com os dados processados.')
    return build_dataset(strict_json(raw), filename)


def load_directory(path):
    root = Path(path)
    if not root.is_dir():
        raise DataError('Pasta de dados não encontrada: ' + str(root))
    files = {str(p.relative_to(root).as_posix()): p.read_bytes() for p in root.rglob('*')
             if p.is_file() and (p.suffix.lower() in ('.geojson', '.csv') or p.name == 'dashboard_config.json')}
    return package_files(files, root.name)


def filter_rows(dataset, search='', filters=None, repeated=False):
    rows = dataset['rows']
    counts = Counter(r['linha_sentido'] for r in rows if r['linha_sentido'])
    query = (search or '').strip().casefold()
    return [r for r in rows if
            (not query or query in ' '.join(value_text(v) for v in r['properties'].values()).casefold())
            and all(not values or r.get(field, '') in values for field, values in (filters or {}).items())
            and (not repeated or (r['linha_sentido'] and counts[r['linha_sentido']] > 1))]


def export_geojson(dataset, rows):
    result = copy.deepcopy(dataset['collection'])
    result['features'] = [copy.deepcopy(dataset['collection']['features'][r['index']]) for r in rows]
    if len(rows) != len(dataset['rows']):
        result.pop('bbox', None)
    return json.dumps(result, ensure_ascii=False, allow_nan=False, indent=2)


def export_csv(dataset, rows):
    # Original properties only; UI identifiers and visual elevations never leak.
    features = dataset['collection']['features']
    fields = list(dict.fromkeys(k for f in features for k in (f.get('properties') or {})))
    out = io.StringIO(newline='')
    writer = csv.DictWriter(out, fieldnames=fields, delimiter=';', lineterminator='\r\n')
    writer.writeheader()
    for row in rows:
        writer.writerow({k: value_text(v) for k, v in (features[row['index']].get('properties') or {}).items()})
    return '\ufeff' + out.getvalue()


def empty_dataset():
    return build_dataset({'type': 'FeatureCollection', 'features': []}, 'Nenhum pacote conectado')
