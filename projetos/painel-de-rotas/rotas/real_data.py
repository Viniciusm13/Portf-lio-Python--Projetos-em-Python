import csv
import io


def original_feature(record):
    return record["original"]


def attribute_columns(records):
    fields=list(dict.fromkeys(k for r in records for k in r['original']['properties']))
    return [('linha_id','Linha ID')]+[(k,k) for k in fields if k!='linha_id']


def attribute_rows(records):
    return [dict(r['original']['properties'],id=r['id']) for r in records]


def export_attributes(records, fields):
    stream=io.StringIO(newline='');writer=csv.DictWriter(stream,fields,delimiter=';',extrasaction='ignore');writer.writeheader()
    for record in records:
        writer.writerow({k:"'"+v if isinstance(v,str) and v.lstrip().startswith(('=','+','-','@')) else v
                         for k,v in record['original']['properties'].items()})
    return '\ufeff'+stream.getvalue()
