"""T2-vs-C5 research view (goal-a-v4-t2-registered-view-v1): numbers come from the pinned sources and every source is
fail-closed on its SHA-256."""
import pytest
from fastapi import HTTPException

from rladpath.api import grounded_v4_t2_research_api as t2


def test_view_numbers_come_from_the_pinned_sources():
    p = t2.payload()
    o = p['overall']
    assert p['integrity'] == 'verified' and p['releaseRunCount'] == 615
    assert o['tasks'] == 41 and o['t2VsC5'] == {'win': 30, 'draw': 11, 'loss': 0}
    assert (o['t2EqualsDp'], o['c5EqualsDp']) == (19, 11)
    assert round(o['dpMinusT2'], 3) == 0.189 and round(o['dpMinusC5'], 3) == 1.149
    assert round(p['seedSd']['t2Mean'], 6) == 0.186833 and round(p['seedSd']['c5Mean'], 6) == 1.040109
    assert p['gate']['qDigestEqualAt50k'] == 615 and p['gate']['passed'] is True and p['gate']['qEntryCounts'] is None
    assert p['fallback']['demo']['t2'] == {'count': 6, 'of': 56, 'rate': 6 / 56}
    assert p['fallback']['demo']['c5'] == {'count': 3, 'of': 42, 'rate': 3 / 42}
    assert p['fallback']['researchC5'] is None and 'Unavailable' in p['fallback']['researchC5Note']
    assert p['training']['t2']['episodes'] == 200000 and p['training']['c5']['registeredEpisodes'] == 50000
    assert all(len(s['sha256']) == 64 and '/' not in s['name'] for s in p['sources'])


def test_a_changed_source_fails_closed(monkeypatch):
    rel = next(iter(t2.PINNED))
    monkeypatch.setitem(t2.PINNED, rel, '0' * 64)
    with pytest.raises(HTTPException) as error:
        t2.t2_registered()
    assert error.value.status_code == 503 and error.value.detail['reason'].startswith('sha_mismatch:')


def test_a_missing_source_fails_closed(monkeypatch):
    monkeypatch.setitem(t2.PINNED, 'report/does-not-exist.json', '0' * 64)
    monkeypatch.setitem(t2.LABELS, 'report/does-not-exist.json', 'missing file')
    with pytest.raises(HTTPException) as error:
        t2.t2_registered()
    assert error.value.status_code == 503 and error.value.detail['reason'] == 'missing:missing file'
