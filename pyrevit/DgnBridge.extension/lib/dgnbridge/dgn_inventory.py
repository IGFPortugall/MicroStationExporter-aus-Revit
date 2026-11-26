"""Structural evidence for DGN experiments; never a SmartSolid acceptance test.

A type-2 cell may contain a SmartSolid, but also ordinary graphics. Type 106
is similarly opaque. Neither an element type nor an XAttribute byte count
proves that a body is present, closed, or usable by MicroStation/CARF.
"""
from collections import Counter
import hashlib
from pathlib import Path


def _walk(entities):
    for entity in entities:
        yield entity
        yield from _walk(entity.get('kind', {}).get('children', []))


def inspect_structure(path):
    import cadkit
    import ezdgn

    path = Path(path)
    data = path.read_bytes()
    version = 'V8' if data[:8] == bytes.fromhex('d0cf11e0a1b11ae1') else 'V7'
    # The semantic reader can recover some objects from an unreadable stream.
    # Such a partial result must not be mistaken for an empty/complete model.
    try:
        raw = ezdgn.scan_v8_objects(data) if version == 'V8' else None
    except ezdgn.DgnError as exc:
        raise ValueError('DGN raw structure is unreadable: ' + str(exc)) from exc
    document = cadkit.read(data).to_dict()
    warnings = document.get('warnings', [])
    unsafe = [w for w in warnings if not (
        w.get('code', '').startswith('dgn.unknown_element.type_')
        or w.get('code') == 'dgn.color_extended_unresolved')]
    if unsafe:
        raise ValueError('DGN inventory cannot use a possibly incomplete read: ' + repr(unsafe))
    models = []
    for model in document['models']:
        entities = model['entities']
        all_entities = list(_walk(entities))
        types = Counter(str(e.get('props', {}).get('dgn.type')) for e in all_entities)
        models.append(dict(
            name=model['name'], top_level_elements=len(entities),
            element_types=dict(sorted(types.items())),
            solid_headers=types['19'], cone_headers=types['23'],
            surface_headers=types['18'] + types['24'],
            cells_requiring_content_check=types['2'],
            extended_elements_requiring_decoder=types['106'],
            mesh_headers=types['105']))
    auxiliary = []
    if raw is not None:
        for model in raw.models:
            for page in model.graphical_auxiliary_pages:
                for record in page.records:
                    auxiliary.append(dict(model=model.index.name,
                                          element_id=record.element_id,
                                          kind=record.kind, bytes=len(record.payload),
                                          sha256=hashlib.sha256(record.payload).hexdigest()))
    return dict(
        schema='dgnbridge.structure.1', file=path.name, bytes=len(data),
        sha256=hashlib.sha256(data).hexdigest(), dgn_version=version,
        models=models, auxiliary_records=auxiliary, reader_warnings=warnings,
        reader='cadkit 0.5.4; V8 raw framing: ezdgn 0.3.2',
        scope='Structure only; headers and opaque payloads are not a BRep proof',
        native_brep_semantics_verified=False, microstation_acceptance=False,
        native_carf_connectors_verified=False)


def transfer_status(source):
    """Describe the missing writer independently of the local OCP solid check."""
    candidates = []
    for fallback in source.get('surface_fallbacks', []):
        for body in fallback.get('bodies', []):
            check = body.get('local_shell_check', {})
            checkpoint = check.get('checkpoint')
            if check.get('passed') and checkpoint:
                candidates.append(dict(key=fallback['key'], body_index=body['body_index'],
                                       file=checkpoint['file'], sha256=checkpoint['sha256'],
                                       format=checkpoint['format']))
    return dict(
        status='blocked_missing_native_brep_writer' if candidates else 'no_closed_brep_candidate',
        closed_brep_candidates=candidates,
        native_brep_bodies_written=0,
        attributes_in_native_dgn=False, native_carf_connectors=False,
        customer_delivery_ready=False,
        reason='OpenCascade BRep is not a DGN SmartSolid payload. A validated native encoder and target-reader check are missing.')
