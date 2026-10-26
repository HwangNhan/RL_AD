import pytest
from scripts.import_kap_dataset import compare_inventory, canonical_inventory


def records():
    return [{'relative_path': 'folder/a.json', 'size': 3, 'sha256': 'a'*64},
            {'relative_path': 'folder/b.json', 'size': 4, 'sha256': 'b'*64}]


def test_order_and_windows_separators_are_not_source_changes():
    old=records();new=[{**r,'relative_path':r['relative_path'].replace('/','\\')} for r in reversed(old)]
    assert compare_inventory(old,new)=={'added':[], 'removed':[], 'changed':[]}


@pytest.mark.parametrize('kind', ['added','removed','changed'])
def test_real_inventory_changes_are_classified(kind):
    old=records();new=records()
    if kind=='added':new.append({'relative_path':'new.txt','size':1,'sha256':'c'*64})
    elif kind=='removed':new.pop()
    else:new[0]['sha256']='c'*64
    diff=compare_inventory(old,new)
    assert len(diff[kind])==1
    assert all(not v for k,v in diff.items() if k!=kind)


def test_colliding_paths_after_normalization_are_rejected():
    with pytest.raises(ValueError,match='Duplicate'):
        canonical_inventory([records()[0],{**records()[0],'relative_path':'folder\\a.json'}])


def test_size_changes_are_not_ignored():
    new=records();new[0]['size']=99
    assert compare_inventory(records(),new)['changed']==['folder/a.json']
