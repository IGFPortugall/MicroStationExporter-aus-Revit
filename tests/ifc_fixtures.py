"""Small analytic IFC controls, explicitly synthetic and separate from Revit model tests."""

import math
from pathlib import Path
import ifcopenshell
from dgnbridge.package import PackageWriter, write_json


def control_case(parent):
    parent = Path(parent)
    file = ifcopenshell.file(schema="IFC4")
    def axis(origin=(0.,0.,0.), x=(1.,0.,0.)):
        return file.createIfcAxis2Placement3D(file.createIfcCartesianPoint(list(origin)), file.createIfcDirection([0.,0.,1.]), file.createIfcDirection(list(x)))
    context = file.createIfcGeometricRepresentationContext(None,"Model",3,1e-6,axis(),None)
    units = file.createIfcUnitAssignment([file.createIfcSIUnit(None,"LENGTHUNIT",None,"METRE"),
                                         file.createIfcSIUnit(None,"PLANEANGLEUNIT",None,"RADIAN")])
    file.createIfcProject(ifcopenshell.guid.new(),None,"Analytic IFC controls",None,None,None,None,[context],units)
    z = file.createIfcDirection([0.,0.,1.])
    pipe = file.createIfcExtrudedAreaSolid(file.createIfcCircleHollowProfileDef("AREA",None,None,0.1,0.02),axis(),z,1.5)
    ring_position = file.createIfcAxis2Placement2D(file.createIfcCartesianPoint([0.4,0.]),None)
    ring = file.createIfcCircleHollowProfileDef("AREA",None,ring_position,0.05,0.01)
    bend = file.createIfcRevolvedAreaSolid(ring,axis(),file.createIfcAxis1Placement(file.createIfcCartesianPoint([0.,0.,0.]),file.createIfcDirection([0.,1.,0.])),math.pi/2)
    outer = file.createIfcExtrudedAreaSolid(file.createIfcRectangleProfileDef("AREA",None,None,3.,0.2),axis(),z,2.8)
    cut = file.createIfcExtrudedAreaSolid(file.createIfcRectangleProfileDef("AREA",None,None,0.9,0.4),axis((0.,0.,0.8)),z,1.2)
    wall = file.createIfcBooleanResult("DIFFERENCE",outer,cut)
    descriptions = [("pipe",pipe,(0.4,0.,0.),(1.,0.,0.),math.pi*(.1**2-.08**2)*1.5,["CylindricalFace"],False),
                    ("bend",bend,(0.,0.,1.5),(1.,0.,0.),math.pi*(.05**2-.04**2)*.4*math.pi/2,["RevolvedFace"],False),
                    ("wall",wall,(3.,0.,0.),(0.,1.,0.),3*.2*2.8-.9*.2*1.2,["PlanarFace"],True)]
    rows, records, refs = [], [], {}
    def port(owner, number, origin, direction, peer=None):
        return dict(key=owner+":"+str(number),owner_key=owner,id=number,origin_mm=origin,axis_z=direction,axis_x=[0.,1.,0.],
                    direction="Bidirectional",shape="Round",dimensions_mm=dict(radius=50.),domain="DomainPiping",
                    references=[] if peer is None else [dict(element_key=peer.split(":")[0],connector_key=peer,relation="physical")])
    for key, body, origin, x, volume, face_types, linked in descriptions:
        shape = file.createIfcShapeRepresentation(context,"Body","CSG" if key == "wall" else "SweptSolid",[body])
        product = file.create_entity("IfcBuildingElementProxy",GlobalId=ifcopenshell.guid.new(),Name=key,
                                    ObjectPlacement=file.createIfcLocalPlacement(None,axis(origin,x)),Representation=file.createIfcProductDefinitionShape(None,None,[shape]))
        rows.append(dict(key=key,ifc_guid=product.GlobalId))
        refs[key] = dict(volume_m3=volume,face_types=face_types)
        ports=[]
        if key == "pipe":
            ports=[port(key,0,[400.,0.,0.],[0.,0.,-1.],"outside:9"),port(key,1,[400.,0.,1500.],[0.,0.,1.],"bend:1")]
        if key == "bend":
            ports=[port(key,1,[400.,0.,1500.],[0.,0.,-1.],"pipe:1"),port(key,2,[0.,0.,1100.],[-1.,0.,0.])]
        record=dict(key=key,source_key="synthetic",unique_id=key,name=key,link_path=["rotated_link"] if linked else [],
                    connectors=ports,parameters=[dict(selection_key="name:text",scope="instance",name="Pr\u00fcfwert",status="value",value="M\u00fcller \U0001f6aa "*500),
                                                dict(selection_key="name:zero",scope="instance",name="Zero",status="value",value=0),
                                                dict(selection_key="name:unset",scope="instance",name="Unset",status="unset",value=None)])
        records.append(record)
    refs["wall"]["bounds_mm"] = [[2900.,-1500.,0.],[3100.,1500.,2800.]]
    writer=PackageWriter(str(parent))
    for record in records:
        writer.add(record,None)
    writer.finish(dict(issues=[],limitations=["Synthetic controls; not exported from Revit"]))
    source = parent/"control.ifc"
    mapping = parent/"mapping.json"
    file.write(str(source))
    write_json(str(mapping),dict(route="synthetic_analytic_controls",elements=rows,source_solids=refs))
    return dict(package=Path(writer.path),ifc=source,mapping=mapping,products=rows)
