"""Read-only disk usage of the project: size per top-level folder and per second-level folder, and the biggest files.

    python scripts/r3_probes/rr_disk_usage.py [<root>] [<depth>]
"""
import os
import sys

SEP = chr(92)


def long(p):
    p = os.path.abspath(p)
    return p if p.startswith(SEP * 2 + '?') else SEP * 2 + '?' + SEP + p


def walk(root):
    sizes, files, big = {}, {}, []
    for dp, dn, fn in os.walk(long(root)):
        rel = dp[len(long(root)):].lstrip(SEP).replace(SEP, '/')
        for f in fn:
            try:
                s = os.path.getsize(os.path.join(dp, f))
            except OSError:
                continue
            parts = rel.split('/') if rel else []
            for d in range(0, min(len(parts), 3) + 1):
                key = '/'.join(parts[:d]) or '.'
                sizes[key] = sizes.get(key, 0) + s
                files[key] = files.get(key, 0) + 1
            big.append((s, (rel + '/' + f).lstrip('/')))
    return sizes, files, big


def main(root='.', depth='2'):
    sizes, files, big = walk(root)
    depth = int(depth)
    print(f"TOTAL {sizes.get('.', 0) / 2**20:,.0f} MiB in {files.get('.', 0)} files")
    for k, v in sorted(sizes.items(), key=lambda kv: -kv[1]):
        if k != '.' and k.count('/') < depth and v > 20 * 2**20:
            print(f'{v / 2**20:9,.0f} MiB {files[k]:7d} files  {k}')
    print('--- 25 largest files ---')
    for s, p in sorted(big, reverse=True)[:25]:
        print(f'{s / 2**20:9,.1f} MiB  {p}')


if __name__ == '__main__':
    main(*sys.argv[1:3])
