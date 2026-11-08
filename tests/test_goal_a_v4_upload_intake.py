"""ZIP bytes are checked in memory; tests create no archive on disk."""
import io
import json
import zipfile

import pytest
from rladpath.api.grounded_v4_intake import inspect_upload_bytes


def make_zip(malicious=False):
    data=io.BytesIO()
    with zipfile.ZipFile(data,'w') as z:
        for kind in ('users','groups','computers','domains','gpos','ous','containers'):
            z.writestr('sample_'+kind+'.json',json.dumps({'meta':{'type':kind,'version':5,'count':0},'data':[]}))
        if malicious:z.writestr('../escape.json','{}')
    return data.getvalue()


def test_upload_inspection_is_deterministic_and_in_memory():
    raw=make_zip(); a=inspect_upload_bytes(raw);b=inspect_upload_bytes(raw)
    assert a['sha256']==b['sha256'] and len(a['sha256'])==64
    assert set(a['loaded'])=={'users','groups','computers','domains','gpos','ous','containers'}


def test_upload_rejects_traversal_and_malformed():
    with pytest.raises(ValueError):inspect_upload_bytes(make_zip(malicious=True))
    with pytest.raises(ValueError):inspect_upload_bytes(b'not-a-zip')
