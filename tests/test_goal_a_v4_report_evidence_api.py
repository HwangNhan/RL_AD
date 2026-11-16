"""The report-evidence view must serve exactly the numbers printed in the report (v3.5: Tables 41, 43, 46, 61, 62 and the
technique risk matrix) and must fail closed when a pinned file changes."""
import pytest

from rladpath.api import goal_a_v4_report_evidence_api as m


@pytest.fixture(scope='module')
def d():
    return m.payload()


def test_chokes_table_62(d):
    c = d['chokes']
    assert c['total'] == {'tasks': 41, 'candidates': 290, 'tasksWithSingleEdgeChoke': 27, 'verifiedChokes': 67, 'minimalCutSets': 18}
    rows = {r['profile']: (r['tasks'], r['candidates'], r['tasksWithSingleEdgeChoke'], r['verifiedChokes'], r['minimalCutSets']) for r in c['perProfile']}
    assert rows == {'ACL_PROFILE': (10, 100, 7, 7, 7), 'KERBEROS_PROFILE': (10, 40, 10, 30, 0), 'GPO_PROFILE': (10, 38, 10, 30, 0),
                    'MIXED_PROFILE': (10, 101, 0, 0, 10), 'FULL_PROFILE': (1, 11, 0, 0, 1)}
    assert (c['inconclusive'], c['fullModelProvenChokes'], c['distinctChokeEdges'], c['distinctCutSets'], c['edgesInCutSets'],
            c['mostSharedChokeTaskCount']) == (0, 67, 14, 18, 26, 20)
    assert c['distinctChokeEdgesByType'] == {'ADD_MEMBER': 2, 'GRANT_RIGHT': 1, 'KERBEROAST': 10, 'SESSION_CREDENTIAL_ACCESS': 1}


def test_hotspots_and_nodes(d):
    h, n = d['hotspots'], d['nodeChokes']
    assert (h['edgesAttemptedEveryEpisode'], h['topEdgeIsVerifiedChoke'], h['tasksWithoutChokeTopEdgeClass']) == (41, 10, {'HIGH_IMPACT_REMEDIATION_EDGE': 14})
    assert round(h['minOccupancyOfChokes'], 2) == 0.30
    assert (n['nodesTested'], n['nodeChokes'], n['byType']) == (129, 47, {'Computer': 10, 'GPO': 10, 'User': 27})


def test_technique_matrix(d):
    t = {r['actionType']: r for r in d['techniqueMatrix']}
    a = t['ADD_MEMBER']
    assert (a['tasks'], round(a['meanPs'], 3), round(a['meanPd'], 3), round(a['dpAttempts'], 3), round(a['deltaPGoalIfBlocked'], 3),
            a['inconclusiveTasks'], a['tasksUnreachableIfBlocked'], a['verifiedChokes']) == (41, 0.821, 0.100, 0.737, 0.559, 14, 27, 27)
    assert round(t['SESSION_CREDENTIAL_ACCESS']['deltaPGoalIfBlocked'], 3) == 0.121 and t['TAKE_OWNERSHIP']['dpAttempts'] == 0
    assert len(t) == 10


def test_sensitivity_table_61(d):
    rows = {r['profile']: r['cells'] for r in d['sensitivity']['rows']}
    assert (round(rows['GPO_PROFILE']['wide']['qMinusDijkstra'], 3), round(rows['GPO_PROFILE']['base']['qMinusDijkstra'], 3)) == (12.299, -1.784)
    assert round(rows['FULL_PROFILE']['det100']['dpMinusQ'], 3) == 2.520 and round(rows['ACL_PROFILE']['narrow']['qMinusDijkstra'], 3) == 2.552


def test_development_table_41(d):
    r = {x['policy']: x for x in d['development']['rows']}
    t2 = r['T2 Staged']
    assert (round(t2['meanQMinusDijkstra'], 3), round(t2['medianQMinusDijkstra'], 4), round(t2['meanDpMinusQ'], 3), round(t2['medianDpMinusQ'], 3),
            round(t2['medianSeedStd'], 3), round(t2['medianFallback'], 3)) == (12.390, 13.2802, 0.416, 0.066, 0.037, 0.040)
    assert round(r['K1-50k']['medianQMinusDijkstra'], 4) == 13.2923 and round(r['C5-50k (K0)']['meanDpMinusQ'], 3) == 1.523
    assert (d['development']['k4Decision'], d['development']['t2Decision'], d['development']['t2FailedGates']) == ('NO_HYBRID_PROMOTION', 'NO_STAGED_PROMOTION', ['G5'])


def test_oos_table_43(d):
    o = {x['policy']: x for x in d['oos']['policies']}
    assert (o['T2']['winDrawLoss'], o['C5-50k']['winDrawLoss'], o['T2']['tasksEqualDp']) == ([49, 0, 0], [47, 0, 2], 41)
    assert (round(o['T2']['meanQMinusDijkstra'], 3), [round(x, 3) for x in o['T2']['bootstrap95']]) == (9.012, [6.808, 11.400])
    assert (d['oos']['failedGates'], d['oos']['decision']) == (['V1', 'V7'], 'T2_VALIDATION_NOT_PASSED_NO_DEPLOYMENT')


def test_demo_readiness_table_46(d):
    r = {x['demo']: x for x in d['demoReadiness']['demos']}
    assert round(r['Demo1']['q'], 4) == 56.4938 and round(r['Demo2']['c5JobQ'], 4) == 13.8781
    assert r['Demo2']['fallbackC5'] == {'count': 7, 'of': 49}
    v2 = r['Demo2_MultiRoute_VerifiedChoke_v2']
    assert (v2['fallbackT2'], v2['fallbackC5'], v2['gates']['D4'], v2['passed']) == ({'count': 6, 'of': 56}, {'count': 3, 'of': 42}, False, False)


def test_fails_closed_on_changed_file(monkeypatch):
    key = 'unique'
    rel, sha, label = m.F[key]
    monkeypatch.setitem(m.F, key, (rel, '0' * 64, label))
    with pytest.raises(m.EvidenceIntegrityError) as err:
        m.payload()
    assert err.value.reason == f'sha_mismatch:{label}'
