#!/usr/bin/env python3
"""Check the declared SDK requirements against the current source-built plugin kit."""
import argparse
import hashlib
import json
from pathlib import Path
import subprocess
import sys
import tempfile


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--core', required=True, type=Path)
    parser.add_argument('--sdk', required=True, type=Path)
    args = parser.parse_args()
    root = args.sdk.resolve()
    catalogue = root / 'sdk-catalogue.json'
    requirements = json.loads(Path(__file__).with_name('consumer-requirements.json').read_text(encoding='utf-8'))
    requirements['source_sha'] = subprocess.check_output(
        ['git', '-C', str(args.core), 'rev-parse', 'HEAD'], text=True).strip()
    requirements['catalogue_sha256'] = hashlib.sha256(catalogue.read_bytes()).hexdigest()
    with tempfile.TemporaryDirectory(prefix='scuba-sdk-requirements-') as directory:
        manifest = Path(directory) / 'requirements.json'
        manifest.write_text(json.dumps(requirements), encoding='utf-8')
        return subprocess.call([
            sys.executable, '-I', str(root / 'tools/sdk_consumer_requirements.py'),
            '--requirements', str(manifest), '--catalogue', str(catalogue),
            '--registry', str(root / 'status_registry.json'),
        ])


if __name__ == '__main__':
    sys.exit(main())
