"""Verified, timestamped research archive and narrowly scoped workspace cleanup."""
import argparse
from datetime import datetime, timezone
import hashlib
import json
import os
from pathlib import Path
import shutil
import zipfile

ROOT=Path(__file__).resolve().parents[1]
EXCLUDED={'node_modules','.venv','venv','__pycache__','.pytest_cache','.runtime','.git','dist'}


def digest(path):
    with Path(path).open('rb') as stream:
        return hashlib.file_digest(stream,'sha256').hexdigest()


def temporary(name):
    return name.startswith(('.pytest_', '.validation_', '.refactor_'))


def checked(path,root=ROOT):
    path=Path(path).absolute();root=Path(root).resolve()
    if path==root or root not in path.parents:raise ValueError(f'Outside workspace: {path}')
    for ancestor in [path,*path.parents]:
        if ancestor.is_symlink() or ancestor.is_junction():raise ValueError(f'Reparse point refused: {ancestor}')
        if ancestor==root:break
    if path.resolve()!=path:raise ValueError(f'Unexpected resolved path: {path}')
    return path


def files(root,exclude=False):
    def failed(error):raise error
    for directory,folders,names in os.walk(root,followlinks=False,onerror=failed):
        if exclude:folders[:]=[n for n in folders if n not in EXCLUDED and not temporary(n)]
        for name in folders+names:checked(Path(directory)/name,root)
        for name in sorted(names):
            path=Path(directory)/name
            if exclude and path.suffix in ('.pyc','.pyo','.tsbuildinfo'):continue
            yield path


def verify(folder):
    folder=Path(folder); manifest=json.loads((folder/'inventory.json').read_text())
    archive=folder/'repository_before.zip'
    with zipfile.ZipFile(archive) as z:
        if set(z.namelist())!=set(manifest):raise ValueError('Archive inventory mismatch')
        for name,row in manifest.items():
            with z.open(name) as stream:
                actual=hashlib.file_digest(stream,'sha256').hexdigest()
            if actual!=row['sha256'] or z.getinfo(name).file_size!=row['bytes']:
                raise ValueError(f'Archive content mismatch: {name}')
    receipt={'archive':str(archive),'sha256':digest(archive),'files':len(manifest),
             'bytes':archive.stat().st_size,'verified_all_members':True}
    (folder/'verification.json').write_text(json.dumps(receipt,indent=2))
    return receipt


def create(parent):
    parent=Path(parent).resolve()
    if parent==ROOT or ROOT in parent.parents:raise ValueError('Archive must be outside repository')
    folder=parent/('RL-ADPath_'+datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%S%fZ'))
    folder.mkdir(parents=True,exist_ok=False)
    inventory={};cache=[]
    for p in ROOT.iterdir():
        if p.is_dir() and temporary(p.name):
            checked(p)
            contents=list(files(p))
            cache.append({'path':p.name,'kind':'reproducible pytest/development temp',
                          'files':len(contents),'bytes':sum(f.stat().st_size for f in contents),
                          'sample':[f.relative_to(p).as_posix() for f in contents[:8]]})
    (folder/'temporary_inventory.json').write_text(json.dumps(cache,indent=2))
    with zipfile.ZipFile(folder/'repository_before.zip','x',compression=zipfile.ZIP_DEFLATED,compresslevel=1) as z:
        for path in files(ROOT,exclude=True):
            relative=path.relative_to(ROOT).as_posix()
            inventory[relative]={'bytes':path.stat().st_size,'sha256':digest(path)}
            z.write(path,relative,compress_type=zipfile.ZIP_STORED if path.suffix=='.zip' else zipfile.ZIP_DEFLATED)
    (folder/'inventory.json').write_text(json.dumps(inventory,indent=2))
    print(json.dumps(verify(folder),indent=2),flush=True)
    return folder


def clean(folder):
    folder=Path(folder);receipt=verify(folder)
    inventory=json.loads((folder/'inventory.json').read_text())
    targets=['datasets/A1','datasets/ADSynth_Large','A3/normalized/oct16_standalone','raw',
             'validation_20261018','validation_security_20261018','validation_baseline.log','cleanup_baseline.log',
             'frontend/public/data/a1_results.json']
    targets += [p.relative_to(ROOT).as_posix() for p in (ROOT/'outputs').iterdir() if p.name!='.gitkeep']
    active={'a3_baseline.yaml','a3_acl_abuse.yaml','a3_kerberoast.yaml','a3_restored.yaml'}
    targets += [p.relative_to(ROOT).as_posix() for p in (ROOT/'configs/datasets').glob('*.yaml') if p.name not in active]
    targets += [p.relative_to(ROOT).as_posix() for p in (ROOT/'configs/scenarios').glob('*.yaml')
                if p.name not in {'a3_acl_addmember.yaml','a3_kerberoast_tgs.yaml'}]
    # Prove every proposed historical removal is present, byte-identical in the verified archive.
    checked_targets=[];blocked=[]
    for relative in targets:
        path=checked(ROOT/relative)
        if not path.exists():continue
        try:members=list(files(path,exclude=True)) if path.is_dir() else [path]
        except PermissionError as error:
            blocked.append({'path':relative,'reason':str(error),'removed':False});continue
        for member in members:
            name=member.relative_to(ROOT).as_posix()
            if name not in inventory or digest(member)!=inventory[name]['sha256']:
                raise ValueError(f'Unarchived or changed file; cleanup aborted: {name}')
        checked_targets.append(path)
    cache=[checked(ROOT/row['path']) for row in json.loads((folder/'temporary_inventory.json').read_text())]
    # Cache traversal is checked in full; never follow junctions into other workspaces.
    accessible_cache=[]
    for path in cache:
        if path.exists():
            try:list(files(path))
            except PermissionError as error:
                blocked.append({'path':path.relative_to(ROOT).as_posix(),'reason':str(error),'removed':False});continue
            accessible_cache.append(path)
    deleted=[]
    for path in checked_targets+accessible_cache:
        if not path.exists():continue
        try:
          if path.is_dir():
            # Remove excluded dependency junctions themselves, never their targets.
            for directory,folders,_ in os.walk(path,followlinks=False):
                for name in list(folders):
                    child=Path(directory)/name
                    if child.is_symlink() or child.is_junction():
                        checked(child.parent)
                        if child.name not in EXCLUDED:raise ValueError(f'Unclassified reparse point: {child}')
                        if child.is_junction():os.rmdir(child)
                        else:child.unlink()
                        folders.remove(name)
            list(files(path))  # no links remain anywhere under the exact resolved target
            shutil.rmtree(path)
          else:path.unlink()
        except PermissionError as error:
            blocked.append({'path':path.relative_to(ROOT).as_posix(),'reason':str(error),'removed':False});continue
        deleted.append(path.relative_to(ROOT).as_posix())
    (folder/'cleanup_receipt.json').write_text(json.dumps({'archive_verified':receipt,'removed':deleted,'blocked':blocked},indent=2))
    print(json.dumps({'removed':len(deleted),'blocked':blocked,'receipt':str(folder/'cleanup_receipt.json')},indent=2))


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('command',choices=['create','verify','clean'])
    parser.add_argument('--archive-parent',type=Path)
    parser.add_argument('--archive',type=Path)
    args=parser.parse_args()
    if args.command=='create':create(args.archive_parent)
    elif args.command=='verify':print(json.dumps(verify(args.archive),indent=2))
    else:clean(args.archive)


if __name__=='__main__':main()
