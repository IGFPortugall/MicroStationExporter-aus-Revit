"""Optional DGN reader diagnostic in an existing licensed AutoCAD installation.

Uses a new transient drawing; no client drawing is opened or saved. This is
not an export backend and does not prove MicroStation/CARF compatibility.
"""
import argparse
from collections import Counter
import hashlib
import json
from pathlib import Path
import re
import subprocess

from probe_autocad_dgn import script_path


def probe(console, source, output):
    console, source, output = map(lambda p: Path(p).resolve(), (console, source, output))
    if not console.is_file() or not source.is_file():
        raise ValueError('Existing Core Console and DGN file required')
    source_path = script_path(source)
    output.mkdir(exist_ok=False)
    script = output/'probe.scr'
    script.write_text('\n'.join([
        '(setvar "FILEDIA" 0)', '(setvar "CMDECHO" 1)',
        '_.-DGNIMPORT', source_path, '', '_Master', '',
        '(princ "\\nDGNBRIDGE_IMPORT_FINISHED\\n")',
        '(setq en (entnext))',
        '(while en (princ (strcat "\\nDGNBRIDGE_ENTITY=" (cdr (assoc 0 (entget en))) "\\n")) (setq en (entnext en)))',
        '_.QUIT', '_Y', '']), encoding='utf-8')
    try:
        run = subprocess.run([str(console), '/s', str(script), '/l', 'de-DE'],
                             cwd=str(output), stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                             timeout=45, creationflags=getattr(subprocess, 'CREATE_NO_WINDOW', 0))
        raw, code = run.stdout, run.returncode
    except subprocess.TimeoutExpired as exc:
        raw, code = exc.stdout or b'', 124
    log = raw.decode('utf-16le' if b'\x00' in raw[:80] else 'utf-8', errors='replace').replace('\r', '')
    (output/'console.log').write_text(log, encoding='utf-8')
    finished = bool(re.search(r'^DGNBRIDGE_IMPORT_FINISHED$', log, re.M)) and code == 0
    counts = Counter(re.findall(r'^DGNBRIDGE_ENTITY=(\w+)$', log, re.M))
    report = dict(status='imported' if finished else 'probe_failed', process_exit_code=code,
                  source_file=source.name, source_sha256=hashlib.sha256(source.read_bytes()).hexdigest(),
                  entity_types=dict(counts), imported_entities=sum(counts.values()),
                  imported_3dsolid_entities=counts['3DSOLID'],
                  solid_geometry_validated=False, microstation_acceptance=False)
    if finished and not counts['3DSOLID']:
        report['status'] = 'no_3dsolid_imported'
    (output/'report.json').write_text(json.dumps(report, indent=2), encoding='utf-8')
    return report


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--console', required=True)
    parser.add_argument('--source', required=True)
    parser.add_argument('--output', required=True)
    args = parser.parse_args()
    result = probe(args.console, args.source, args.output)
    print(json.dumps(result, indent=2))
    raise SystemExit(1 if result['status'] == 'probe_failed' else 0)
