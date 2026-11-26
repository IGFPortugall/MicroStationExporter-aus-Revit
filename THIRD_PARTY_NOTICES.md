# Third-party components

The project's own code is MIT licensed. The following free dependencies are installed into a local, ignored Python virtual environment; their distributions include their licenses. No paid SDK, ODA runtime or MicroStation installation is used.

| Component | Version | License | Use |
|---|---|---|---|
| [cadkit / pycadkit](https://github.com/TNYCL/cadkit) | 0.5.4 | MIT OR Apache-2.0 | DGN V8 writer and round-trip reader |
| [ezdgn](https://github.com/monozukuri-ai/ezdgn) | 0.3.2 | MIT | Independent V8 parsing, triangle coordinates and tag-owner dependencies |
| [olefile](https://github.com/decalage2/olefile) | 0.47 | BSD-2-Clause | Independent OLE compound-file structure check |
| [GDAL](https://github.com/OSGeo/gdal) test fixture | SHA-256 pinned in assets | MIT-style | Source for bundled empty 3D seed |
| [IfcOpenShell](https://github.com/IfcOpenShell/IfcOpenShell) | 0.9.0.post1 | LGPL-3.0-or-later | Optional IFC test: read/write IFC and extract native BRep geometry |
| [CadQuery OCP bindings](https://github.com/CadQuery/OCP) (`cadquery-ocp-novtk` and proxy) | 8.0.1.1.0 | Apache-2.0 for bindings | Optional IFC test: OpenCascade body validity, volume, topology and surfaces |

The OCP wheels additionally contain the OpenCascade geometry kernel, governed by its own bundled licenses. Dependency license files remain in the isolated environment. The IFC test uses no paid SDK or service.

The experimental native V7 writer uses the public ISFF description and GDAL v3.11.0 dgnlib as format references. Its additional seed is `assets/seed_v7_3d.dgn`; provenance and hashes are in `assets/README.md`. MIT acknowledgements for dgnlib are retained in [DGNLIB-NOTICE.txt](assets/DGNLIB-NOTICE.txt). It uses the existing IFC-test environment, without another SDK or paid dependency.

The derived GDAL seed is redistributed in `assets/seed3d.dgn`, with provenance and reproduction steps in [assets/README.md](assets/README.md) and the upstream [license text](assets/GDAL-LICENSE.txt).

Revit and pyRevit retain their own licenses. Revit is an existing requirement, not supplied here. The absence of a paid DGN SDK does not imply full support for every DGN entity or native application connector.
