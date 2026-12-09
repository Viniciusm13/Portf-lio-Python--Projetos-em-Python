"""Small recut references; full table records stay on the server until opened."""
from collections import OrderedDict
from threading import RLock


def reference_ids(reference):
    if isinstance(reference,list):
        return [row['id'] for row in reference]
    return list((reference or {}).get('ids',[]))


def reference_count(reference):
    return len(reference_ids(reference))


class TableDataRepository:
    def __init__(self, load_rows, max_entries=8):
        self.load_rows=load_rows
        self.max_entries=max_entries
        self.cache=OrderedDict()
        self.lock=RLock()

    def describe(self, ids, version='static'):
        ids=list(ids)
        return {'kind':'table-reference-v1','ids':ids,'count':len(ids),'version':version}

    def resolve(self, reference):
        # Direct row arrays are accepted for legacy imports and table utilities.
        if isinstance(reference,list): return reference
        if not reference: return []
        ids=tuple(reference_ids(reference))
        version=reference.get('version','static')
        key=(version,ids)
        with self.lock:
            if key not in self.cache:
                self.cache[key]=self.load_rows(ids,version)
            self.cache.move_to_end(key)
            while len(self.cache)>self.max_entries:self.cache.popitem(last=False)
            return self.cache[key]
