"""Explicit hash-only manifest creation for synthetic/organized datasets."""
import argparse
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'src'))
from rladpath.data.manifest import generate_manifest


def main():
    parser = argparse.ArgumentParser(description='Create manifest.json; never overwrite an existing manifest')
    parser.add_argument('dataset_dir')
    args = parser.parse_args()
    generate_manifest(args.dataset_dir)
    print(f'Created {Path(args.dataset_dir) / "manifest.json"}')


if __name__ == '__main__':
    main()
