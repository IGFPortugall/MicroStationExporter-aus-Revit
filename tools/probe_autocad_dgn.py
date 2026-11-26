"""Optional diagnostic for an already installed/licensed AutoCAD, not a backend.

Creates only a new transient drawing containing a box and a control line.
Does not load client drawings, install software or activate a license.
A successful DGNEXPORT message is deliberately not a solid-transfer proof.
"""
import argparse
import collections
import hashlib
import json
from pathlib import Path
import re
import subprocess


def script_path(path):
    value=Path(path).resolve().as_posix()
    if any(c in value for c in ('\r','\n','"')):
        raise ValueError('Path cannot be represented safely in an AutoCAD script')
    return value


def probe(console,seed,output):
    import cadkit
    console,seed,output=Path(console).resolve(),Path(seed).resolve(),Path(output).resolve()
    if not console.is_file() or not seed.is_file():
        raise ValueError('Existing AutoCAD Core Console and 3D DGN seed are required')
    target=output/'box_and_line.dgn'
    script='\n'.join([
        '(setvar "FILEDIA" 0)', '(setvar "CMDECHO" 1)', '(setvar "INSUNITS" 4)',
        '(command "_.BOX" "_non" \'(0 0 0) "_non" \'(10 20 0) 30)',
        '(princ (strcat "\\nDGNBRIDGE_SOURCE_TYPE=" (cdr (assoc 0 (entget (entlast)))) "\\n"))',
        '(command "_.LINE" "_non" \'(50 0 0) "_non" \'(50 20 30) "")',
        '(princ (strcat "\\nDGNBRIDGE_SOURCE_COUNT=" (itoa (sslength (ssget "_X"))) "\\n"))',
        '_.-DGNEXPORT','_V8',script_path(target),'_Sub','',script_path(seed),
        '(princ "\\nDGNBRIDGE_AFTER_EXPORT\\n")','_.QUIT','_Y',''])
    # No overwrite, including stale results from an earlier diagnostic run.
    output.mkdir(exist_ok=False)
    script_file=output/'probe.scr'
    script_file.write_text(script,encoding='utf-8')
    try:
        run=subprocess.run([str(console),'/s',str(script_file),'/l','de-DE'],
                           cwd=str(output),stdout=subprocess.PIPE,stderr=subprocess.STDOUT,
                           timeout=45,creationflags=getattr(subprocess,'CREATE_NO_WINDOW',0))
        raw,code=run.stdout,run.returncode
    except subprocess.TimeoutExpired as exc:
        raw,code=exc.stdout or b'',124
    log=raw.decode('utf-16le' if b'\x00' in raw[:80] else 'utf-8',errors='replace').replace('\r\r\n','\n')
    (output/'console.log').write_text(log,encoding='utf-8')
    source_verified=bool(re.search(r'^DGNBRIDGE_SOURCE_TYPE=3DSOLID\s*$',log,re.M)
                         and re.search(r'^DGNBRIDGE_SOURCE_COUNT=2\s*$',log,re.M))
    if code or not source_verified or not target.is_file():
        report=dict(status='probe_failed',process_exit_code=code,source_verified=source_verified,
                    solid_transfer_verified=False,customer_delivery_ready=False)
    else:
        document=cadkit.read(str(target)).to_dict()
        entities=[e for m in document['models'] for e in m['entities']]
        types=collections.Counter(str(e.get('props',{}).get('dgn.type')) for e in entities)
        only_line=len(entities)==1 and entities[0]['kind']['type']=='line'
        report=dict(status='solid_missing' if only_line else 'requires_solid_semantic_check',
                    process_exit_code=code,source_verified=True,
                    source_entities={'3DSOLID':1,'LINE':1},output_entities=len(entities),
                    output_dgn_types=dict(types),output_warnings=document.get('warnings',[]),
                    output_models=[dict(name=m['name'],reader_is_3d=m['is_3d']) for m in document['models']],
                    dgn_sha256=hashlib.sha256(target.read_bytes()).hexdigest(),
                    dgn_bytes=target.stat().st_size,solid_transfer_verified=False,
                    customer_delivery_ready=False,
                    limitation='Reader structure check only. Any future solid output needs geometry and target-application checks.')
    report.update(console=str(console),seed_sha256=hashlib.sha256(seed.read_bytes()).hexdigest())
    (output/'report.json').write_text(json.dumps(report,indent=2),encoding='utf-8')
    return report


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--console',required=True)
    parser.add_argument('--seed',required=True)
    parser.add_argument('--output',required=True)
    args=parser.parse_args()
    result=probe(args.console,args.seed,args.output)
    print(json.dumps(result,indent=2))
    raise SystemExit(1 if result['status']=='probe_failed' else 0)
