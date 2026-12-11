# Copyright (c) 2026 Timothy Charles Holborn
# CC BY-NC-ND 4.0 https://creativecommons.org/licenses/by-nc-nd/4.0/
"""Wave 68 typed anatomy actions. Native proof workflow adapted from Wave 65–67."""
import io
import json
import math
import os
import re
import subprocess
import sys
from collections import Counter, defaultdict
from hashlib import sha256
from pathlib import Path
from struct import iter_unpack, unpack_from

HERE = Path(__file__).resolve().parent
SYNTH = Path("C:/github/synth/target-prod/debug/synth.exe")
SYNTH_SHA = "8f482ddbda9bf10644d927b88e6f6a25159f6f4ace2f8bcd087a06382a177e04"
JOB = "RT-ACTIONS"
PRODUCER = "w68-p5-rt-actions-vibescript"
ASSET = "urn:qualia:anatomy:medical-atlas:runtime:adult-reference:typed-vibescript-selective-surface-highlight-cutaway-and-literature-query-action-envelope-skl2:r2"
SLUG = ASSET.split(":")[-2]
WALL = ASSET + "#registered-bronchial-and-ductal-tissue"
CAVITIES = {
    "bronchus": ("superior-lobar-bronchial-action-lumen","Right superior lobar bronchial lumen"),
    "duct": ("hepatopancreatic-ductal-action-lumen","Hepatopancreatic ductal lumen"),
}
COPYRIGHT = "Copyright (c) 2026 Timothy Charles Holborn"
LICENSE = "CC BY-NC-ND 4.0"
LICENSE_URI = "https://creativecommons.org/licenses/by-nc-nd/4.0/"
RIGHTS = dict(copyright=COPYRIGHT, license=LICENSE, licenseIri=LICENSE_URI)
NOTICE = f"# {COPYRIGHT}\n# {LICENSE} {LICENSE_URI}\n"
SEAL_DIR = "native-fields"
PLANES = {}
N = 72


def sha(path):
    return sha256(Path(path).read_bytes()).hexdigest()

def pin(path, expected=None):
    actual = sha(path)
    if expected and actual != expected:
        raise SystemExit(f"digest mismatch {path}\n expected {expected}\n actual   {actual}")
    return {"path": Path(path).as_posix(), "sha256": actual, "bytes": Path(path).stat().st_size}

def write_text(path, text, overwrite=False):
    path.parent.mkdir(parents=True, exist_ok=True)
    if path.exists():
        prior = path.read_text(encoding="utf-8")
        if prior != text and not overwrite:
            raise SystemExit(f"refusing to overwrite differing {path}")
        if prior == text:
            return pin(path)
    path.write_text(text, encoding="utf-8", newline="\n")
    return pin(path)

def write_json(path, doc, overwrite=False):
    return write_text(path, json.dumps(doc, indent=2, ensure_ascii=False) + "\n", overwrite=overwrite)

def assemble_vibe(name, keys):
    parts = ",".join(f'{{key: "{key}", mesh: {key}}}' for key in keys)
    return f'let {name} = capability.invoke("hypermedia.manifold.sweep_assembly_profile", {{title: "{name}", parts: [{parts}]}});'

def native(args, log, check=True):
    if sha(SYNTH) != SYNTH_SHA:
        raise RuntimeError("Pinned Synth executable digest changed")
    env = dict(os.environ,SYNTH_INPUT_ROOT=r"C:\github",SYNTH_OUTPUT_ROOT=str(HERE))
    result = subprocess.run([str(SYNTH),*map(str,args)],cwd=HERE,env=env,
                            capture_output=True,encoding="utf-8",timeout=2400)
    log.write_text(result.stdout+"\n"+result.stderr,encoding="utf-8")
    if check and result.returncode:
        raise RuntimeError(f"Pinned Synth failed ({result.returncode}), see {log}")
    return result

def invoke(name, operation, args):
    return f'let {name} = capability.invoke("hypermedia.{operation}", {args});'

def seal(scope, resolution):
    return invoke("sealed","manifold.seal_sdf_brick_10d",
                  f'{{mesh:wall_mesh,entity_iri:"{ASSET}",wall_iri:"{WALL}",lumen_iri:"{cavity(scope)}",'
                  f'resolution:{resolution},padding:0.004,narrow_band_voxels:4.0}}')

def preflight(vibe):
    if any(Path(f).parent == HERE.parent.parent for f in re.findall(r'"([^"\n]+\.q42)"', vibe)):
        raise RuntimeError("Vault output resolves to production root")
    denied = r'boolean_3d"\s*,\s*\{[^}]*op\s*:\s*"union"|seal_leaf_assembly_10d|compile_vertebrate_anatomy_10d|import_mesh|fovea_cutter|scale\s*:\s*\[\s*-\d'
    if re.search(denied,vibe):
        raise RuntimeError("Generated Vibe contains a forbidden operation")

def source(blocks, resources, inputs=()):
    files=[f'{{key:"{filename}",resource:{resource}}}' for filename,resource in resources.items()]
    files += [f'{{key:"{name}",kind:"{kind}",input:"{name}"}}' for name,kind in inputs]
    return "\n".join([*blocks,"let mut asset = {files:["+",\n".join(files)+"]};",""])

def execute_vibe(folder,vibe,out,inputs=()):
    folder.mkdir(parents=True,exist_ok=True)
    preflight(vibe)
    file=folder/"source.vibe"
    if file.exists() and file.read_text(encoding="utf-8") != vibe:
        raise RuntimeError(f"Retain existing source and use a new run: {file}")
    if (folder/out).exists():
        if not (folder/"export").is_dir():
            raise RuntimeError(f"Existing native bundle lacks its export: {folder/out}")
        return
    file.write_text(vibe,encoding="utf-8")
    args=["produce","--profile","files","--quality-profile","production16","--source",file]
    for key,kind,path in inputs:
        args.extend(["--input",key,kind,path])
    native([*args,"--out",folder/out,"--export-dir",folder/"export"],folder/"produce.log")

def cavity(scope):
    return ASSET+"#"+CAVITIES[scope][0]



def inspect_leaf(path):
    raw = path.read_bytes()
    if raw[:6] != b"10d\0\2\0":
        raise RuntimeError(f"Expected v2 10D: {path}")
    table, count = unpack_from("<II", raw, 56)
    sections = {}
    for row in range(table, table + count*24, 24):
        offset, length = unpack_from("<II", raw, row+4)
        sections[raw[row]] = raw[offset:offset+length]
    identity = sections[15]
    typed = {unpack_from("<H", identity, row+8)[0]
             for row in range(112, len(identity), 48)}
    mesh = sections[1]
    flags, vertices, triangles = unpack_from("<HxxII", mesh)
    end = 40 + 6*vertices
    points = list(iter_unpack("<HHH", mesh[40:end]))
    faces = [tuple(points[index] for index in tri)
             for tri in iter_unpack("<HHH" if flags & 1 else "<III", mesh[end:])]
    edges = Counter()
    directed = Counter()
    incident = defaultdict(list)
    for index, (a, b, c) in enumerate(faces):
        for vertex in (a, b, c):
            incident[vertex].append(index)
        for edge in ((a,b), (b,c), (c,a)):
            edges[tuple(sorted(edge))] += 1
            directed[edge] += 1
    pending = set(range(len(faces)))
    shells = []
    while pending:
        active = [pending.pop()]
        six_volume = 0
        size = 0
        while active:
            i = active.pop()
            a, b, c = faces[i]
            size += 1
            six_volume += (a[0]*(b[1]*c[2]-b[2]*c[1])
                           - a[1]*(b[0]*c[2]-b[2]*c[0])
                           + a[2]*(b[0]*c[1]-b[1]*c[0]))
            for point in (a, b, c):
                for neighbor in incident[point]:
                    if neighbor in pending:
                        pending.remove(neighbor)
                        active.append(neighbor)
        shells.append({"triangles": size, "signedSixVolumeQuantized": six_volume})
    return {
        "meshTriangles": triangles, "meshVertices": vertices,
        "coordinateWeldedVertices": len(set(points)), "coordinateWeldedEdges": len(edges),
        "coordinateWeldedEulerCharacteristic": len(set(points))-len(edges)+triangles,
        "hasHolo": 0x306 in typed, "hasSdfb": 0x307 in typed and 0x18 in sections,
        "hasCbld": 0x305 in typed, "hasSkl2": 0x10 in sections, "hasAref": 0x301 in typed,
        "boundaryEdges": sum(n == 1 for n in edges.values()),
        "nonmanifoldEdges": sum(n > 2 for n in edges.values()),
        "unbalancedEdges": sum(directed[a,b] != directed[b,a] for a,b in edges),
        "degenerateFaces": sum(len(set(face)) < 3 for face in faces),
        "shells": sorted(shells, key=lambda shell: abs(shell["signedSixVolumeQuantized"]), reverse=True),
    }

def save(path, data):
    path.parent.mkdir(parents=True,exist_ok=True)
    path.write_text(json.dumps({**RIGHTS,**data},indent=2)+"\n",encoding="utf-8")

def sha_mesh(path):
    raw=path.read_bytes()
    table,count=unpack_from("<II",raw,56)
    for row in range(table,table+count*24,24):
        if raw[row]==1:
            offset,length=unpack_from("<II",raw,row+4)
            return sha256(raw[offset:offset+length]).hexdigest()
    raise RuntimeError(f"No inline mesh in {path}")

def decode_geometry(path):
    raw=path.read_bytes()
    table,count=unpack_from("<II",raw,56)
    entry=next(row for row in range(table,table+count*24,24) if raw[row]==1)
    offset,length=unpack_from("<II",raw,entry+4)
    mesh=raw[offset:offset+length]
    flags,_,nv,nt,*bounds=unpack_from("<HHII6f",mesh)
    end=40+nv*6
    coords=[tuple(lo+(hi-lo)*k/65535 for lo,hi,k in zip(bounds[:3],bounds[3:],vertex))
            for vertex in iter_unpack("<HHH",mesh[40:end])]
    faces=list(iter_unpack("<HHH" if flags&1 else "<III",mesh[end:]))
    if len(faces)!=nt:
        raise RuntimeError(f"Unexpected section mesh layout for {path}")
    return coords,faces

def section_contours(mesh, plane, retain_points=False):
    points, faces = mesh
    distances=[sum(a*b for a,b in zip(p,plane))+plane[3] for p in points]
    pivot=max(range(3),key=lambda i:abs(plane[i]))
    u,v=[i for i in range(3) if i != pivot]
    links=defaultdict(set)
    for a,b,c in faces:
        cross=[]
        for i,j in ((a,b),(b,c),(c,a)):
            di,dj=distances[i],distances[j]
            if (di < 0)==(dj < 0):
                continue
            t=di/(di-dj)
            cross.append(tuple(round(points[i][k]+t*(points[j][k]-points[i][k]),8) for k in (u,v)))
        if len(cross)==2 and cross[0] != cross[1]:
            a,b=cross
            links[a].add(b)
            links[b].add(a)
    if any(len(adj)!=2 for adj in links.values()):
        raise ValueError("Non-closed section intersection")
    unseen=set(links)
    rings=[]
    while unseen:
        first=unseen.pop()
        ring=[first]
        prev,current=first,min(links[first])
        while current != first:
            unseen.remove(current)
            ring.append(current)
            prev,current=current,next(p for p in links[current] if p!=prev)
        rings.append(ring)
    def inside(point, ring):
        x,y=point
        return sum((a[1]>y)!=(b[1]>y) and x<(b[0]-a[0])*(y-a[1])/(b[1]-a[1])+a[0]
                   for a,b in zip(ring,ring[1:]+ring[:1]))%2
    results=[]
    for ring in rings:
        nested=sum(inside(ring[0],other) for other in rings if other is not ring)%2==1
        area=abs(sum(a[0]*b[1]-b[0]*a[1] for a,b in zip(ring,ring[1:]+ring[:1])))/(2*abs(plane[pivot]))
        mins=[min(p[k] for p in ring) for k in range(2)]
        maxs=[max(p[k] for p in ring) for k in range(2)]
        results.append(dict(enclosedPositiveContour=nested,areaM2=area,
                            axes=[u,v],boundsM=[mins,maxs],vertices=len(ring)))
        if retain_points: results[-1]["points"] = ring
    return sorted(results,key=lambda row:-row["areaM2"])



def sub(a,b):
    return a[0]-b[0],a[1]-b[1],a[2]-b[2]


def cross(a,b):
    return a[1]*b[2]-a[2]*b[1],a[2]*b[0]-a[0]*b[2],a[0]*b[1]-a[1]*b[0]


def dot(a,b):
    return a[0]*b[0]+a[1]*b[1]+a[2]*b[2]


def edge_hits(source, target):
    target_a, target_b, target_c = target
    v, w = sub(target_b,target_a), sub(target_c,target_a)
    for a,b in zip(source,source[1:]+source[:1]):
        direction = sub(b,a)
        p = cross(direction,w)
        det = dot(v,p)
        if abs(det) < 1e-17:
            continue
        tvec = sub(a,target_a)
        u = dot(tvec,p)/det
        if not -1e-8 <= u <= 1+1e-8:
            continue
        q = cross(tvec,v)
        h = dot(direction,q)/det
        if h < -1e-8 or h+u > 1+1e-8:
            continue
        t = dot(w,q)/det
        if 1e-6 < t < 1-1e-6:
            return True
    return False


def intersection_screen(mesh):
    from itertools import product
    points,faces = mesh
    index = defaultdict(list)
    size = .003
    triangles = [tuple(points[i] for i in face) for face in faces]
    lower = [tuple(min(p[k] for p in tri) for k in range(3)) for tri in triangles]
    upper = [tuple(max(p[k] for p in tri) for k in range(3)) for tri in triangles]
    crossings = []
    tested = 0
    for i,tri in enumerate(triangles):
        cells = list(product(*(range(math.floor(a/size),math.floor(b/size)+1)
                               for a,b in zip(lower[i],upper[i]))))
        for j in {j for cell in cells for j in index[cell]}:
            other = triangles[j]
            if any(a in other for a in tri):
                continue
            if any(upper[i][k] < lower[j][k] or upper[j][k] < lower[i][k] for k in range(3)):
                continue
            tested += 1
            if edge_hits(tri,other) or edge_hits(other,tri):
                crossings.append([i,j])
        for cell in cells:
            index[cell].append(i)
    return {"testedAabbOverlaps":tested, "properNonAdjacentCrossings":crossings,
            "coordinateToleranceM":.000003}


def section_member(scope):
    return f"{scope}-section-source.10d"


def normalize(plane):
    magnitude=math.sqrt(sum(v*v for v in plane[:3]))
    return [v/magnitude for v in plane]


def read_cbor(stream):
    # QBDL v1 writes a definite-length CBOR footer.
    def take(count):
        data = stream.read(count)
        if len(data) != count:
            raise ValueError("Truncated CBOR footer")
        return data

    header = take(1)[0]
    kind, extra = divmod(header, 32)
    if extra >= 28:
        raise ValueError("Unsupported CBOR header")
    value = extra if extra < 24 else int.from_bytes(take(1 << (extra - 24)), "big")
    if kind == 0:
        return value
    if kind == 1:
        return -1 - value
    if kind == 2:
        return take(value)
    if kind == 3:
        return take(value).decode("utf-8")
    if kind == 4:
        return [read_cbor(stream) for _ in range(value)]
    if kind == 5:
        return {read_cbor(stream): read_cbor(stream) for _ in range(value)}
    if kind == 7 and extra in (20, 21, 22):
        return {20: False, 21: True, 22: None}[extra]
    raise ValueError("Unsupported CBOR type in package index")

def verify_hmc_members(bundle, export, names):
    """Verify native bundle contents against their indexed and exported bytes."""
    verified = {}
    with bundle.open("rb") as stream:
        header = stream.read(64)
        version, flags, count, start, size, total = unpack_from("<HHIQQQ", header, 4)
        if header[:4] != b"QBDL" or version != 1 or total != bundle.stat().st_size or start+size != total:
            raise RuntimeError(f"Invalid QBDL bundle structure: {bundle}")
        stream.seek(start)
        index = io.BytesIO(stream.read(size))
        rows = read_cbor(index)
        entries = {row["key"]:row for row in rows}
        if count != len(entries) or index.tell() != size:
            raise RuntimeError(f"Invalid QBDL member index: {bundle}")
        for name in names:
            key = "outputs/" + name
            row = entries[key]
            offset,length = row["offset"],row["length"]
            if offset < 64 or offset%(4096 if flags & 1 else 64) or offset+length > start:
                raise RuntimeError(f"Invalid QBDL member extent: {key}")
            stream.seek(offset)
            data = stream.read(length)
            digest = sha256(data).hexdigest()
            if digest != bytes(row["sha256"]).hex() or digest != sha(export/name):
                raise RuntimeError(f"QBDL member digest mismatch: {key}")
            verified[key] = digest
    return verified


def q(value):
    return json.dumps(value,ensure_ascii=False)


def numseq(items):
    return "["+", ".join(f"{v:.9f}".rstrip("0").rstrip(".") if v else "0" for v in items)+"]"


def sparql(vault,query,log,limit=1500):
    ret=native(["sparql","--vault",vault,"--query",query,"--limit",limit,"--format","json"],log)
    return json.loads(ret.stdout)["bindings"]


def confirm_identity(run):
    results={}
    for key,base,vault,items in (("fma",FMA_BASE,FMA_VAULT,FMA_IDENTITIES),
                                 ("uberon",UBERON_BASE,UBERON_VAULT,UBERON_IDENTITIES)):
        check={}
        for number,label in items.items():
            iri=base+str(number)
            rows=sparql(vault,f"SELECT ?label WHERE {{ <{iri}> <http://www.w3.org/2000/01/rdf-schema#label> ?label }}",
                        run/f"{key}-{number}-label.log",16)
            labels=[row["?label"] for row in rows]
            if not any(value.split("@",1)[0]==label for value in labels):
                raise RuntimeError(f"Pinned source IRI {iri} expected {label}: {labels}")
            check[iri]=labels
        results[key]={"vault":pin(vault),"labels":check}
    save(run/"identity.json",{"ontologyReadback":results,"pinnedSynth":pin(SYNTH,SYNTH_SHA)})
    return results


LABEL = "Typed selective anatomy highlight, cutaway and evidence lookup"
NS = "https://schema.qualiadb.org/medical-atlas#"
FMA_VAULT = Path("C:/github/ontology/biomedical/FMA/fma.q42")
UBERON_VAULT = Path("C:/github/ontology/biomedical/uberon/uberon.q42")
FMA_BASE = "http://purl.org/sig/ont/fma/fma"
UBERON_BASE = "http://purl.obolibrary.org/obo/UBERON_"
FMA_IDENTITIES = {7397:"Right superior lobar bronchus",15076:"Hepatopancreatic ampulla",14667:"Common bile duct"}
UBERON_IDENTITIES = {"0005244":"lobar bronchus of right lung cranial lobe","0004913":"hepatopancreatic ampulla","0001174":"common bile duct"}
PREFIX = NOTICE+f"""@prefix a: <{NS}> .
@prefix rdfs: <http://www.w3.org/2000/01/rdf-schema#> .
@prefix dct: <http://purl.org/dc/terms/> .
@prefix fma: <{FMA_BASE}> .
@prefix uberon: <{UBERON_BASE}> .
@prefix xsd: <http://www.w3.org/2001/XMLSchema#> .
@prefix skos: <http://www.w3.org/2004/02/skos/core#> .
"""


def frag(key):
    return f"<{ASSET}#{key}>"


def cavity_iri_gate(run,cuts,attempt):
    export=run/"export"
    leaf=export/(SLUG+".10d")
    raw=leaf.read_bytes()
    table,count=unpack_from("<II",raw,56)
    sections={}
    for row in range(table,table+count*24,24):
        offset,length=unpack_from("<II",raw,row+4)
        sections[raw[row]]=raw[offset:offset+length]
    semantic_sections={k:len(v) for k,v in sections.items() if b"CBLD" in v}
    semantic_blob=b"".join(sections[k] for k in semantic_sections)
    strings={scope:cavity(scope).encode() in raw for scope in CAVITIES}
    semantic_strings={scope:cavity(scope).encode() in semantic_blob for scope in CAVITIES}
    reports={}
    for name,row in cuts.items():
        desc=export/"sections"/(name+".json")
        source_10d=export/section_member(row["scope"])
        data=json.loads(desc.read_bytes())
        groups={group["surface_region"]:group["iri"] for group in data["pick_groups"] if group["index_count"]>0}
        valid=(groups.get(2)==cavity(row["scope"]) and groups.get(1)==WALL and
               data["source_sha256"]==sha(source_10d) and data["lumen_triangles"]>=350 and
               data["cut_wall_triangles"]>=200)
        reports[name]={**row,"label":CUT_LABELS[name][0],"reason":CUT_LABELS[name][1],
                       "pass":valid,"wallTriangles":data["cut_wall_triangles"],
                       "lumenTriangles":data["lumen_triangles"],"pickGroups":groups,
                       "source":pin(source_10d),"descriptor":pin(desc)}
    raw_geo=json.loads((attempt/"plane-registration.json").read_bytes())["exactControls"]
    exact={name:{"plane":plane,"contours":raw_geo[name],
                 "lumenPickEnabled":False,"case":"full-GA18-mixed-parent"} for name,plane in EXACT_PLANES.items()}
    vessel_ids={key:(ASSET+"#"+key).encode() in semantic_blob
                for key in ("umbilical-artery-a","umbilical-artery-b","umbilical-vein")}
    passed=(all(strings.values()) and all(semantic_strings.values()) and all(vessel_ids.values())
            and all(report["pass"] for report in reports.values()))
    save(run/"cavity-iri-gate.json",{"pass":passed,"primaryStringTable":strings,
         "primaryCbldStrings":semantic_strings,"semanticSectionTags":list(semantic_sections),
         "sections":reports,"exactControls":exact,"primaryThreeVesselCbldIds":vessel_ids})
    if not passed:
        raise RuntimeError(f"Native cutaway semantic gate failed, strings {strings}, CBLD {semantic_strings}")
    return reports


def reopen_overlay(run):
    strict=run/"strict"
    strict.mkdir(exist_ok=True)
    main=run/f"{SLUG}.hmc"
    replay=strict/main.name
    if not replay.exists():
        native(["produce","--reopen",main,"--out",replay,"--export-dir",strict/"export"],run/"reopen.log")
    if sha(replay)!=sha(main):
        raise RuntimeError("Strict replay digest differs from canonical HMC")
    return replay


def preview_overlay(run):
    dest=run/"preview"
    if not dest.exists():
        native(["preview","--asset",run/"export"/(SLUG+".10d"),"--out",dest,"--hmc",run/(SLUG+".hmc"),
                "--asset-key",f"outputs/{SLUG}.10d"],run/"preview.log")
    for view in ("front","side","three-quarter"):
        if not (dest/f"{view}-view-assumed.png").is_file():
            raise RuntimeError(f"Missing native {view} view")
    return dest


def verify_overlay(run):
    result=native(["verify-outputs",run/"export"],run/"verify.log")
    report=json.loads(result.stdout)
    if report["overall_technical_status"]!="pass":
        raise RuntimeError("Native output verification failed")
    return report


def validate_overlay(run,metrics):
    model_inputs={
        "height_or_length_m":(.067,"Derived"),
        "body_mass_kg":("Unspecified for local specimen","ModelAssumption"),
        "cortical_bmd_g_cm3":("Unspecified for nonosseous specimen","ModelAssumption"),
        "kinematic_solver_regime":("SKL2 declarative SKL2 static interactive address registration","ModelAssumption"),
        "joint_swing_twist_limits":([.16,.16,-.16,.16],"ModelAssumption"),
        "musculotendon_actuation_pathways":("Unspecified for paired anatomical teaching assets","ModelAssumption"),
        "multiscale_strata_l0_l6":(["L0","L1","L2","L3","L4","L5","L6QuantumPhysics"],"Derived"),
    }
    fields=[{"name":key,"value":value,"claim_basis":basis} for key,(value,basis) in model_inputs.items()]
    payload={"subject_class":"HumanAnatomy","asset_10d_path":str(run/"export"/(SLUG+".10d")),
             "fields":fields,"data_ttl":(run/"element.n3").read_text(encoding="utf-8"),
             "shapes_ttl":(run/"element.shacl.ttl").read_text(encoding="utf-8")}
    save(run/"parameter-ledger.json",{"subjectClass":"HumanAnatomy","fields":fields,"measuredGeometry":metrics,
                                     "unknowns":list(CAVEATS)})
    init={"protocolVersion":"2025-03-26","capabilities":{},"clientInfo":{"name":PRODUCER,"version":"1"}}
    requests=[
        {"jsonrpc":"2.0","id":1,"method":"initialize","params":init},
        {"jsonrpc":"2.0","method":"notifications/initialized"},
        {"jsonrpc":"2.0","id":2,"method":"tools/call","params":{"name":"synth_validate_model","arguments":payload}},
    ]
    env=dict(os.environ,SYNTH_INPUT_ROOT=r"C:\github",SYNTH_OUTPUT_ROOT=str(HERE))
    result=subprocess.run([str(SYNTH),"mcp"],cwd=HERE,env=env,input="\n".join(map(json.dumps,requests))+"\n",
                          capture_output=True,encoding="utf-8",timeout=180,check=True)
    (run/"validate.log").write_text(result.stdout+"\n"+result.stderr,encoding="utf-8")
    response=next(row["result"] for row in map(json.loads,result.stdout.splitlines()) if row.get("id")==2)
    data=response.get("structuredContent")
    if data is None:
        data=json.loads(response["content"][0]["text"])
    if response.get("isError") or data.get("status")!="pass" or not data["shacl_extension_validation"]["conforms"]:
        raise RuntimeError("Native HumanAnatomy and SHACL conformance failed")
    return data






BRONCHUS_ROOT=Path("C:/github/synth/production/anatomy-wave26/resp-lungs/right-superior-lobar-bronchus/r2")
BRONCHUS_SOURCE=BRONCHUS_ROOT/"src/superior-lobar.vibe"
BRONCHUS_HMC=Path("C:/github/anatomy/working/medical-atlas/production-wave-27/evidence/supporting/anatomy-wave26/resp-lungs/right-superior-lobar-bronchus/r2/dist/right-superior-lobar-bronchus.hmc")
DUCT_ROOT=Path("C:/github/synth/production/anatomy-wave65/var-biliary-pancreatic-r2")
DUCT_SOURCE=DUCT_ROOT/"author.py"
DUCT_HMC=DUCT_ROOT/"canonical/adult-hepatopancreatic-ampulla-of-vater-cystic-duct-and-pancreatic-divisum-variant-lumens.hmc"
STUDIES={
    "bronchus":[
        ("https://pubmed.ncbi.nlm.nih.gov/29725762/","Variations of right bronchial tree: a study with multi-detector CT",
         "Human multidetector CT series reports variation in the branching of the right superior lobar bronchus."),
        ("https://pmc.ncbi.nlm.nih.gov/articles/PMC4454828/","An analysis of variations in the bronchovascular pattern of the right upper lobe using three-dimensional CT angiography and bronchography",
         "Three-dimensional human CT angiography and bronchography characterize different right upper-lobe bronchovascular branching patterns."),
    ],
    "duct":[
        ("https://pubmed.ncbi.nlm.nih.gov/27797245/","Pancreaticobiliary Ductal Anatomy in the Normal Population",
         "Human dissection shows variability in the presence and length of a common channel at the pancreaticobiliary junction."),
        ("https://pubmed.ncbi.nlm.nih.gov/25731646/","A study on the human pancreaticobiliary duct system and ampulla region with their clinical considerations",
         "Human anatomic study identifies multiple modes of termination of the pancreaticobiliary ducts."),
    ],
}
WALLS={scope:ASSET+"#"+scope+"-action-wall" for scope in CAVITIES}
CUTS={
  "coronal-selective-bronchial-accent-oblique":("bronchus",normalize([0,.2,1,-.012])),
  "axial-compound-region-pick":("bronchus",[0,1,0,0]),
  "axial-duct-companion":("duct",[0,1,0,0]),
  "sagittal-action-target":("duct",[1,0,0,-.021]),
}
CUT_NAMES={name:name+".json" for name in CUTS}
SQ2=math.sqrt(.5)


def transform_bronchus(p):
    a,b,c=(p[0]-.00625,p[1]-.00028,p[2]-.00035)
    return (-.020+b,SQ2*(a+c),.012+SQ2*(a-c))


def transform_duct(p):
    a,b,c=((p[0]+16)*.001,(p[1]+32)*.001,(p[2]-1.2)*.001)
    return (.021+SQ2*(a+b),SQ2*(-a+b),-.013+c)


def loft(name,rings,caps=False,invert=False,samples=3):
    rows=rings[::-1] if invert else rings
    values=json.dumps([[[round(v,9) for v in p] for p in row] for row in rows],separators=(",",":"))
    return invoke(name,"manifold.loft",
                  f'{{sections:{values},interpolation:"cubic",samples:{samples},caps:{str(caps).lower()}}}')


def bronchus_profiles():
    with BRONCHUS_SOURCE.open(encoding="utf-8") as stream:
        source_text=stream.read()
    start=source_text.index("sections:")+len("sections:")
    rings,_=json.JSONDecoder().raw_decode(source_text[start:].lstrip())
    return [[transform_bronchus(p) for p in ring] for ring in rings]


def duct_profiles():
    # Major-channel outer and inner ampullary leading stations directly trace Wave 65 network().
    # Teaching crop ends close before the source bifurcation, avoiding accessory-duct mislabelling.
    outer=[
        (-18.3,-40,2.2,4.5,4.3),(-18,-38,2,5.2,5.2),(-17,-34,1.5,10.1,10.1),(-15,-29,.7,12.4,12.4),
        (-12,-24,0,17,11),(-11,-21,0,18,11),
    ]
    inner=[
        (-17.5,-37,1.9,2.9,2.9),(-17,-34,1.5,5.5,5.5),(-15,-29,.7,7.3,7.3),
        (-12,-24,0,9.3,5.6),(-11.7,-22.3,0,7.5,4.6),
    ]
    result=[]
    for rows in (outer,inner):
        result.append([[transform_duct((x+rx*math.cos(t),y,z+rz*math.sin(t)))
                         for t in (math.tau*n/N for n in range(N))]
                        for x,y,z,rx,rz in rows])
    return result


def geometry(now="whole"):
    blocks=[f"// {COPYRIGHT}\n// {LICENSE} {LICENSE_URI}",'requires [capability("capability.invoke")];',
            "// Paired teaching display. Right lobar airway positioned separately from the medial ampullary channel."]
    if now in ("whole","bronchus","parts"):
        blocks.append(loft("bronchial_sleeve",bronchus_profiles(),samples=5))
        blocks.append(invoke("bronchial_wall","manifold.solidify",
                             '{mesh:bronchial_sleeve,thickness:0.00115,offset:0.0}'))
    if now in ("whole","duct","parts"):
        outer,inner=duct_profiles()
        blocks.append(loft("ampullary_outer",outer,caps=True,samples=6))
        blocks.append(loft("ampullary_void",inner,caps=True,invert=True,samples=6))
        blocks.append(assemble_vibe("ampullary_parts",["ampullary_outer","ampullary_void"]))
        blocks.append(invoke("ampullary_wall","manifold.realize_instances",
                             '{instances:{prototype:ampullary_parts.mesh,points:[[0,0,0]]}}'))
    if now in ("whole","parts"):
        blocks.append(assemble_vibe("action_pair",["bronchial_wall","ampullary_wall"]))
        blocks.append(invoke("wall_mesh","manifold.realize_instances",
                             '{instances:{prototype:action_pair.mesh,points:[[0,0,0]]}}'))
    else:
        blocks.append(f'let wall_mesh = {"bronchial_wall" if now=="bronchus" else "ampullary_wall"};')
    return blocks


def geometry_probe(attempt):
    destination=attempt/"geometry"
    blocks=geometry("parts")
    resources={}
    for key,mesh in (("whole","wall_mesh"),("bronchus","bronchial_wall"),("duct","ampullary_wall"),("duct-void","ampullary_void")):
        result="leaf_"+key.replace("-","_")
        blocks.append(invoke(result,"manifold.compile_10d",'{mesh:'+mesh+',entity_iri:'+q(ASSET+"#"+key)+'}'))
        resources[key+".10d"]=result
    execute_vibe(destination,source(blocks,resources),"geometry.hmc")
    shapes={key:decode_geometry(destination/"export"/(key+".10d")) for key in resources_to_specs(resources)}
    metrics={key:inspect_leaf(destination/"export"/(key+".10d")) for key in shapes}
    collisions=intersection_screen(shapes["whole"])
    if collisions["properNonAdjacentCrossings"] or any(metrics["whole"][flag] for flag in
            ("boundaryEdges","nonmanifoldEdges","unbalancedEdges","degenerateFaces")):
        save(destination/"geometry-review.json",{"topology":metrics,"intersections":collisions})
        raise RuntimeError("Native geometry screen failed")
    sections={}
    for name,(scope,plane) in CUTS.items():
        observed={key:section_contours(shapes[key],plane) for key in ("bronchus","duct")}
        local=observed[scope]
        if len(local)!=2 or sum(bool(row["enclosedPositiveContour"]) for row in local)!=1:
            raise RuntimeError(f"{name} lacks one true enclosed {scope} contour: {local}")
        if name.startswith("coronal") or name.startswith("sagittal"):
            other="duct" if scope=="bronchus" else "bronchus"
            if observed[other]:
                raise RuntimeError(f"{name} intersects an off-target model")
        sections[name]={"scope":scope,"plane":plane,"meshContours":observed}
    save(destination/"geometry-review.json",{"topology":metrics,"intersections":collisions,
         "sections":sections,"inheritedGeometry":{p.name:pin(p) for p in (BRONCHUS_SOURCE,BRONCHUS_HMC,DUCT_SOURCE,DUCT_HMC)}})
    return destination


def resources_to_specs(resources):
    return [n.removesuffix(".10d") for n in resources]


def rig_source():
    children=[cavity(x) for x in CAVITIES]+list(WALLS.values())+[ASSET+"#compound-action-frame"]
    joints=[f'{{iri:"{ASSET}",swing_twist_rad:[0.0,0.0,0.0,0.0]}}']
    for iri in children:
        joints.append(f'{{iri:"{iri}",parent:0,bone_length_m:0.015,'
                      'swing_twist_rad:[0.0,0.0,0.0,0.0],'
                      'epistemic_tier:6,observation_method:0,confidence_q8:128}')
    return invoke("rigged","kinetics.compile_skl2_rig","{source:sealed.asset,joints:["+",".join(joints)+"]}")


def field_zone(attempt,scope):
    dest=attempt/"fields"/scope
    blocks=geometry(scope)
    term="bronchus" if scope=="whole" else scope
    wall=WALL if scope=="whole" else WALLS[scope]
    blocks.append(invoke("sealed","manifold.seal_sdf_brick_10d",
                         '{mesh:wall_mesh,entity_iri:'+q(ASSET)+',wall_iri:'+q(wall)+
                         ',lumen_iri:'+q(cavity(term))+',resolution:'+str(56 if scope=="whole" else 48)+
                         ',padding:0.003,narrow_band_voxels:4.0}'))
    resources={scope+".sdfb":"sealed.field"}
    if scope=="whole":
        blocks.append(rig_source())
        resources.update({SLUG+".10d":"rigged.container_10d",SLUG+".sdfb":"sealed.field"})
    else:
        resources[section_member(scope)]="sealed.asset"
    execute_vibe(dest,source(blocks,resources),"field.hmc")
    return dest/"export"


def descriptor_pass(attempt):
    dest=attempt/"typed-descriptors-b"
    blocks=[f"// {COPYRIGHT}\n// {LICENSE} {LICENSE_URI}",'requires [capability("capability.invoke")];']
    members={}
    for index,(name,(scope,plane)) in enumerate(CUTS.items()):
        key=section_member(scope)
        result=f"cut_{index}"
        blocks.append(invoke(result,"manifold.configure_interactive_cutaway",
                            '{source:'+q(key)+',plane_abcd:'+numseq(plane)+'}'))
        members["sections/"+name+".json"]=result+".descriptor"
    retained=[(section_member(scope),"10d",attempt/"fields"/scope/"export"/section_member(scope))
              for scope in CAVITIES]
    execute_vibe(dest,source(blocks,members),"descriptors.hmc",retained)
    return dest/"export"


def main():
    attempt=HERE/"attempt-b"
    action=sys.argv[1] if len(sys.argv)>1 else "geometry"
    if action in ("whole","bronchus","duct"):
        field_zone(attempt,action)
    elif action=="descriptors":
        descriptor_pass(attempt)
    else:
        geometry_probe(attempt)


def renderer_graph(field):
    from collections import deque
    from functools import lru_cache
    from itertools import product
    raw=field.read_bytes()
    version,encoding,count=unpack_from("<HBxI",raw,4)
    if raw[:4]!=b"SDFB" or version not in (2,3) or encoding!=1:
        raise ValueError(f"Unrecognized signed field: {field}")
    origin=unpack_from("<3f",raw,12)
    bases=unpack_from("<3f",raw,24)
    scale=unpack_from("<f",raw,36)[0]
    stride=(len(raw)-64)//count
    bricks={}
    for start in range(64,len(raw),stride):
        x,y,z,level=unpack_from("<IIIB",raw,start)
        bricks[level,x,y,z]=start+64
    top=max(k[0] for k in bricks)
    size=[(n*8-1)*2**top+1 for n in unpack_from("<3I",raw,40)]
    spacing=[d/2**top for d in bases]
    @lru_cache(maxsize=200000)
    def sdf(p, level=top):
        x,y,z=p
        key=(level,x//8,y//8,z//8)
        if key in bricks:
            return unpack_from("<h",raw,bricks[key]+2*(x%8+8*(y%8)+64*(z%8)))[0]*scale
        if level==0:
            return 32767*scale
        axes=[[(v//2,1.)] if not v%2 else [(v//2,.5),(v//2+1,.5)] for v in p]
        return sum(wx*wy*wz*sdf((i,j,k),level-1)
                   for (i,wx),(j,wy),(k,wz) in product(*axes))
    def cell(p):
        return tuple(max(0,min(n-1,round((w-o)/d)))
                     for w,o,d,n in zip(p,origin,spacing,size))
    def metres(p):
        return tuple(o+i*d for i,o,d in zip(p,origin,spacing))
    steps=[tuple(s*v for v in edge) for edge in product((0,1),repeat=3) if any(edge) for s in (-1,1)]
    def trace(a,b,permit):
        parent={a:None}
        queue=deque((a,))
        while queue:
            current=queue.popleft()
            if current==b:
                steps_taken=[]
                while current is not None:
                    steps_taken.append(current)
                    current=parent[current]
                return steps_taken[::-1]
            for edge in steps:
                p=tuple(i+j for i,j in zip(current,edge))
                if (p not in parent and all(0<=i<n for i,n in zip(p,size)) and permit(metres(p)) and sdf(p)>0):
                    parent[p]=current
                    queue.append(p)
        raise RuntimeError(f"Renderer positive path absent from {metres(a)} to {metres(b)}")


    def region(seed):
        if sdf(seed)<=0:
            raise RuntimeError(f"Expected positive lumen at {metres(seed)}, got {sdf(seed)}")
        visited={seed}
        queue=deque((seed,))
        while queue:
            p=queue.popleft()
            for e in steps:
                q=tuple(a+b for a,b in zip(p,e))
                if q not in visited and all(0<=a<b for a,b in zip(q,size)) and sdf(q)>0:
                    visited.add(q)
                    queue.append(q)
        return visited


    def boundary(cells):
        return any(any(i in (0,n-1) for i,n in zip(point,size)) for point in cells)

    def sample(point):
        node=cell(point)
        return {"pointM":metres(node),"distanceM":sdf(node)}

    if field.name=="bronchus.sdfb":
        targets=[transform_bronchus(x) for x in ((.00090,.00003,.00006),(.00625,.00028,.00035),
                                                 (.01170,.00070,.00081))]
        seed,middle,last=map(cell,targets)
        route=trace(seed,last,lambda p: abs(p[0]+.020)<.0012 and abs((p[1]-p[2]+.012)*SQ2)<.0016)
        comp=region(middle)
        lower=cell(transform_bronchus((-.002,0,0)))
        upper=cell(transform_bronchus((.0146,.0008,.0009)))
        if lower not in comp or upper not in comp or not boundary(comp) or any(sdf(p)<=0 for p in (seed,middle,last)):
            raise RuntimeError("Open-ended bronchus did not retain expected two outlet paths")
        result={"openEnded":True,"routeM":[metres(p) for p in route],"minimumPathDistanceM":min(sdf(p) for p in route),
                "outsideWitnesses":[metres(lower),metres(upper)],"centerLineSamples":[sample(t) for t in targets]}
    elif field.name=="duct.sdfb":
        targets=[transform_duct(x) for x in ((-17,-34,1.5),(-16,-31,1.2),(-14,-27,.4))]
        seed,middle,last=map(cell,targets)
        route=trace(seed,last,lambda p: 0<p[0]<.05)
        comp=region(middle)
        if boundary(comp) or any(p not in comp for p in (seed,last)):
            raise RuntimeError("Ampullary signed crop leaked or became blocked")
        result={"openEnded":False,"closedCropPositiveNodes":len(comp),"routeM":[metres(p) for p in route],
                "minimumPathDistanceM":min(sdf(p) for p in route),"centerLineSamples":[sample(t) for t in targets]}
    else:
        a=sample(transform_bronchus((.00625,.00028,.00035)))
        b=sample(transform_duct((-16,-31,1.2)))
        if a["distanceM"]<=0 or b["distanceM"]<=0:
            raise RuntimeError("Primary whole signed references lost a lumen center")
        result={"sampledCenters":{"bronchus":a,"duct":b},
                "scope":"Whole teaching scene has one semantic SDF region binding; interactive picks come exclusively from separately validated exact frame native local sections."}
    return {"sha256":sha(field),"dimensions":size,"pitchM":spacing,"neighborCount":len(steps),**result}


def field_review(attempt):
    geom=attempt/"geometry"/"export"
    receipts={}
    for scope in ("whole","bronchus","duct"):
        fields=attempt/"fields"/scope/"export"
        physical=fields/(SLUG+".10d" if scope=="whole" else section_member(scope))
        parent=geom/(scope+".10d")
        if sha_mesh(physical)!=sha_mesh(parent):
            raise RuntimeError(f"Sampled {scope} surface does not match its native geometry probe")
        receipts[scope]={"geometry":pin(parent),"sealed":pin(physical),"meshSHA256":sha_mesh(physical),
                         "signed":renderer_graph(fields/(scope+".sdfb"))}
    save(attempt/"signed-registration.json",receipts)
    return receipts


CAVEATS=(
    "The native paired frame places the adult right superior lobar bronchus segment and a medial hepatopancreatic common-channel crop side by side for teaching. Positions are independent display transforms rather than whole-body spatial registration.",
    "The bronchial surface follows the earlier right superior lobar profile with 1.15 mm modeled wall thickness and open preparation ends. The ampullary crop follows the admitted Wave 65 major-channel profiles, stops before the divergent ducts, and uses analytically closed terminal boundaries.",
    "The precise coronal parent at Z = 12 mm intersects the bronchial wall but its indexed section class returns no enclosed lumen because the cut follows the open sleeve too closely. The named 11.309932° coronal-oblique companion preserves an actual local lumen. The original exact control is retained.",
    "The native axial comparison uses two same-frame local fields at the identical plane Y = 0. The pair supplies separate wall and lumen pick groups. The action host applies selective material overrides only to the exact native descriptor index intervals.",
    "Only synthetic public teaching context was exercised. A separate test host verifies signed consent fixtures before creating trusted VibeScript request context. Production Sanctuary custody, live clinical role verification, real records, and standard visitor deployment are outside this candidate.",
    "Offline literature queries use two fixed scope templates and pinned primary-source summaries in a separate Q42 vault. Evidence lookup supplies citations and reported anatomical variation without diagnosis, treatment, or clinical inference.",
)
PLANE_NOTES={
    "coronal-selective-bronchial-accent-oblique":("coronal-selective-bronchial-accent","Right superior lobar bronchus, 11.31° coronal-oblique",
        "Rule 9d companion. Exact Z = 12 mm crosses the open lobar sleeve on an oblique axis and yields no native lumen cap. This slight rotation isolates a closed local lumen across the same bronchial shaft."),
    "axial-compound-region-pick":("axial-compound-region-pick","Exact axial compound accent, airway component",
        "This exact Y = 0 plane intersects both regions. The same-coordinate bronchial source contributes the independently verified airway wall and lumen to the pair."),
    "axial-duct-companion":("axial-compound-region-pick","Exact axial compound accent, ductal component",
        "The registered duct source contributes independently verified ductal wall and lumen at the same exact Y = 0 plane."),
    "sagittal-action-target":("sagittal-action-target","Sagittal ampullary common-channel target",
        "The prescribed sagittal plane is placed at X = 21 mm in the duct teaching frame and excludes the airway component."),
}


def native_cut_gate(run,attempt,descriptors):
    geo=json.loads((attempt/"geometry/geometry-review.json").read_bytes())
    result={}
    for key,(scope,plane) in CUTS.items():
        path=descriptors/"sections"/(key+".json")
        report=json.loads(path.read_bytes())
        leaf=attempt/"fields"/scope/"export"/section_member(scope)
        groups={g["surface_region"]:g["iri"] for g in report["pick_groups"] if g["index_count"]>0}
        if (groups.get(1)!=WALLS[scope] or groups.get(2)!=cavity(scope) or
            report["cut_wall_triangles"]<200 or report["lumen_triangles"]<350 or
            report["source_sha256"]!=sha(leaf)):
            raise RuntimeError(f"Section {key} did not meet native picker admission: {report}")
        roster,label,reason=PLANE_NOTES[key]
        result[key]={"scope":scope,"roster":roster,"plane":plane,"label":label,"reason":reason,
                     "angleFromPrescribedDegrees":math.degrees(math.atan(.2)) if key.startswith("coronal") else 0,
                     "coordinateOffsetM":-plane[3],"source":pin(leaf),"descriptor":pin(path),"pickGroups":groups,
                     "wallTriangles":report["cut_wall_triangles"],"lumenTriangles":report["lumen_triangles"],
                     "nativeContours":geo["sections"][key]["meshContours"]}
    exact=attempt.parent/"attempt-a"/"typed-descriptors"/"export"/"sections"/"coronal-selective-bronchial-accent.json"
    exact_info=json.loads(exact.read_bytes())
    if exact_info["lumen_triangles"]!=0 or any(g["surface_region"]==2 for g in exact_info["pick_groups"]):
        raise RuntimeError("Unexpected original control topology")
    save(run/"native-cut-gate.json",{"pass":True,"sections":result,"exactCoronal":{
        "plane":[0,0,1,-.012],"lumenPickEnabled":False,"descriptor":pin(exact),
        "wallTriangleCount":exact_info["cut_wall_triangles"],"lumenTriangleCount":0,
        "pairWith":"coronal-selective-bronchial-accent-oblique"}})
    return result


def prepare_literature(run):
    lines=[PREFIX]
    for scope,papers in STUDIES.items():
        for url,title,summary in papers:
            lines.extend((f'<{WALLS[scope]}> a:citedStudy <{url}> .',
                          f'<{url}> a a:PublishedPrimaryAnatomyStudy .',
                          f'<{url}> rdfs:label {q(title)} .',
                          f'<{url}> a:educationalSummary {q(summary)} .',
                          f'<{url}> dct:source <{url}> .'))
    write_text(run/"literature.n3","\n".join(lines)+"\n")
    if not (run/"literature.q42").exists():
        native(["compile","--source",run/"literature.n3","--out",run/"literature.q42","--format","n3"],
               run/"compile-literature.log")
    negative=f"SELECT ?study WHERE {{ <{ASSET}#unadmitted-topic> <{NS}citedStudy> ?study }} LIMIT 8"
    if sparql(run/"literature.q42",negative,run/"sparql-literature-unadmitted.log"):
        raise RuntimeError("Unadmitted educational topic returned evidence rows")


def stage_runtime(run,attempt,sections):
    scratch=attempt/"action-execution"
    scratch.mkdir(exist_ok=True)
    (scratch/"sections").mkdir(exist_ok=True)
    descriptions={}
    for name,row in sections.items():
        scope=row["scope"]
        binding={"path":"sections/"+name+".json","source":section_member(scope),
                 "scope":scope,"sha256":row["descriptor"]["sha256"],"sourceSHA256":row["source"]["sha256"],
                 "wall":WALLS[scope],"lumen":cavity(scope)}
        descriptions[name]=binding
        (scratch/binding["path"]).write_bytes(Path(row["descriptor"]["path"]).read_bytes())
        (scratch/binding["source"]).write_bytes(Path(row["source"]["path"]).read_bytes())
    prepare_literature(run)
    (scratch/"literature.q42").write_bytes((run/"literature.q42").read_bytes())
    pair=sha256(json.dumps(descriptions,sort_keys=True,separators=(",",":")).encode()).hexdigest()
    script=(HERE/"actions.template.vibe").read_text(encoding="utf-8-sig").replace("__MEMBER_REVISION__",pair)
    write_text(run/"actions.vibe",script)
    write_text(scratch/"actions.vibe",script)
    binding={"assetId":ASSET,"revision":pair,"synthSHA256":SYNTH_SHA,"descriptors":descriptions,
             "actionSourceSHA256":sha(run/"actions.vibe"),"literatureSHA256":sha(run/"literature.q42"),
             "studyIris":{topic:[row[0] for row in refs] for topic,refs in STUDIES.items()}}
    save(scratch/"runtime-binding.json",binding)
    save(run/"runtime-binding.json",binding)
    if not (scratch/"action-execution-receipt.json").exists():
        result=subprocess.run(["node",str(HERE/"runtime-witness.mjs"),str(scratch)],
                              cwd=HERE,capture_output=True,encoding="utf-8",timeout=400)
        (scratch/"execute.log").write_text(result.stdout+"\n"+result.stderr,encoding="utf-8")
        if result.returncode:
            raise RuntimeError(f"Pinned VibeScript action witness failed: {scratch/'execute.log'}")
    proof=json.loads((scratch/"action-execution-receipt.json").read_bytes())
    if proof["memberRevision"]!=pair or proof["actionSourceSHA256"]!=sha(run/"actions.vibe"):
        raise RuntimeError("Action evidence not pinned to current runtime member revision")
    (run/"action-execution-receipt.json").write_bytes((scratch/"action-execution-receipt.json").read_bytes())
    return proof,binding


def prepare_overlay(run,sections,binding):
    frame=ASSET+"#compound-action-frame"
    rows=[f'<{ASSET}> a a:AnatomicalAsset .',f'<{ASSET}> rdfs:label {q(LABEL)} .',
          f'<{ASSET}> dct:rights {q(COPYRIGHT)} .',f'<{ASSET}> dct:license <{LICENSE_URI}> .',
          f'<{ASSET}> a:frame <{frame}> .',f'<{ASSET}> a:runtimeRevision {q(binding["revision"])} .',
          f'<{ASSET}> a:actionSourceSHA256 {q(binding["actionSourceSHA256"])} .',
          f'<{ASSET}> a:literatureVaultSHA256 {q(binding["literatureSHA256"])} .']
    for scope,(fragment,label) in CAVITIES.items():
        match=("fma:7397" if scope=="bronchus" else "fma:15076")
        rows.extend((f'<{ASSET}> a:namedCavity <{cavity(scope)}> .',
                     f'<{cavity(scope)}> rdfs:label {q(label)} .',
                     f'<{cavity(scope)}> a:partOf <{WALLS[scope]}> .',
                     f'<{WALLS[scope]}> skos:closeMatch {match} .'))
    for i,(key,row) in enumerate(sections.items()):
        iri=frag(key)
        rows.extend((f'{iri} a a:NamedSection .',
                     f'{iri} rdfs:label {q(row["label"])} .',
                     f'{iri} a:sourceSHA256 {q(row["source"]["sha256"])} .',
                     f'{iri} a:intendedLumen <{cavity(row["scope"])}> .',
                     f'{iri} a:planeABCD {q(numseq(row["plane"]))} .',
                     f'{iri} a:descriptorMember {q("outputs/sections/"+key+".json")} .',
                     f'{iri} a:selectionReason {q(row["reason"])} .'))
    rows.extend((f'{frag("exact-coronal-parent")} a:isolatingAlternative {frag("coronal-selective-bronchial-accent-oblique")} .',
                 f'{frag("exact-coronal-parent")} a:planeABCD "[0, 0, 1, -0.012]" .',
                 f'{frag("exact-coronal-parent")} a:lumenPickEnabled false .',
                 f'{frag("axial-two-region-action")} a:actuationSection {frag("axial-compound-region-pick")}, {frag("axial-duct-companion")} .',
                 f'{frag("axial-two-region-action")} a:regionMask "bronchial-wall+ductal-lumen", "both-lumens" .',
                 f'{frag("literature-request")} a:consentingContext "synthetic-reference-fixture" .',
                 f'{frag("literature-request")} a:diagnosticInference false .',
                 f'{frag("literature-request")} a:offlineEvidenceMember "outputs/literature.q42" .'))
    for scope,papers in STUDIES.items():
        for url,title,info in papers:
            rows.append(f'<{WALLS[scope]}> dct:source <{url}> .')
    for line in CAVEATS:
        rows.append(f'<{ASSET}> rdfs:comment {q(line)} .')
    graph=PREFIX+"\n".join(rows)+"\n"
    for stem in ("element",SLUG):
        write_text(run/f"{stem}.n3",graph)
        vault=run/f"{stem}.q42"
        if not vault.exists():
            native(["compile","--source",run/f"{stem}.n3","--out",vault,"--format","n3"],run/f"compile-{stem}.log")
    rights=PREFIX+f'<{ASSET}> dct:rights {q(COPYRIGHT)} ; dct:creator "Timothy Charles Holborn" ; dct:license <{LICENSE_URI}> .\n'
    write_text(run/"authorship.n3",rights)
    write_text(run/"rights/authorship.n3",rights)
    write_text(run/"partonomy-rules.n3",PREFIX+"""{ ?a a:partOf ?b . ?b a:partOf ?c . } => { ?a a:partOf ?c . } .
{ ?a a:actuationSection ?b . ?b a:intendedLumen ?c . } => { ?a a:mayAddress ?c . } .
""")
    write_text(run/"element.shacl.ttl",PREFIX+"""
@prefix sh: <http://www.w3.org/ns/shacl#> .
a:AssetShape a sh:NodeShape .
a:AssetShape sh:targetClass a:AnatomicalAsset .
a:AssetShape sh:property a:CavityProperty .
a:CavityProperty sh:path a:namedCavity .
a:CavityProperty sh:minCount 2 .
a:CavityProperty sh:maxCount 2 .
a:CavityProperty sh:nodeKind sh:IRI .
a:SectionShape a sh:NodeShape .
a:SectionShape sh:targetClass a:NamedSection .
a:SectionShape sh:property a:LumenProperty .
a:SectionShape sh:property a:HashProperty .
a:SectionShape sh:property a:PlaneProperty .
a:LumenProperty sh:path a:intendedLumen .
a:LumenProperty sh:minCount 1 .
a:LumenProperty sh:maxCount 1 .
a:LumenProperty sh:nodeKind sh:IRI .
a:HashProperty sh:path a:sourceSHA256 .
a:HashProperty sh:minCount 1 .
a:HashProperty sh:maxCount 1 .
a:PlaneProperty sh:path a:planeABCD .
a:PlaneProperty sh:minCount 1 .
a:PlaneProperty sh:maxCount 1 .
""")
    write_text(run/"element.shex",NOTICE+f"""PREFIX a: <{NS}>
PREFIX rdfs: <http://www.w3.org/2000/01/rdf-schema#>
START = @<AnatomicalAsset>
<AnatomicalAsset> {{ a:namedCavity @<Lumen> {{2}} ; a:runtimeRevision LITERAL }}
<Lumen> {{ a:partOf IRI ; rdfs:label LITERAL }}
<Section> {{ a:intendedLumen @<Lumen> ; a:planeABCD LITERAL ; a:sourceSHA256 LITERAL }}
<CompoundAction> {{ a:actuationSection @<Section> {{2}} ; a:regionMask LITERAL + }}
<Payload> @<LoadedHmcPayload> OR @<WireframeStub>
<LoadedHmcPayload> {{ a:containsSection @<Section> + }}
<WireframeStub> {{ rdfs:label LITERAL }}
""")
    manifest=NOTICE+f"""schema: yaml-ld-q42/v2
"@id": {q(ASSET)}
"@type": HumanAnatomy
label: {q(LABEL)}
license: {q(LICENSE_URI)}
copyright: {q(COPYRIGHT)}
species: Homo sapiens
age: adult-reference
coordinate_frame: "Independent registered airway and duct teaching placements in metres"
primary: {q("outputs/"+SLUG+".10d")}
field: {q("outputs/"+SLUG+".sdfb")}
element_graph: "outputs/element.q42"
anatomical_graph: {q("outputs/"+SLUG+".q42")}
action_program: "outputs/actions.vibe"
action_fixture: "synthetic public reference teaching consent"
literature_vault: "outputs/literature.q42"
runtime_revision: {q(binding["revision"])}
strata:
  L0: "Native surface and signed sets"
  L1: "SKL2 anatomy action anchor registration"
  L2: "Airway mucosa and duct wall, material response unbound"
  L3: "Offline non-diagnostic literature only"
  L4: "Bronchial and ductal compartments"
  L5: "Whole-organ location outside independent display fixtures"
  L6: L6QuantumPhysics
sections:
"""
    for name,row in sections.items():
        manifest+=f'  {name}:\n    roster_key: {row["roster"]}\n    label: {q(row["label"])}\n    plane_abcd: {numseq(row["plane"])}\n    angle_degrees: {row["angleFromPrescribedDegrees"]:.9f}\n    offset_m: {row["coordinateOffsetM"]:.9f}\n    reason: {q(row["reason"])}\n'
    write_text(run/"manifest.q42.yaml",manifest)
    write_text(run/"species.md",f"# {LABEL}\n\n{COPYRIGHT}\n\n{LICENSE} {LICENSE_URI}\n\n"+"\n\n".join(CAVEATS)+"\n")


def dissection(attempt):
    folder=attempt/"dissection"
    blocks=geometry("whole")
    blocks.append(invoke("section_walls","manifold.bisect_plane",
                         '{mesh:wall_mesh,plane_origin:[0,0,0],plane_normal:[0,1,0],'
                         'clear_outer:true,clear_inner:false,fill_cap:false}'))
    blocks.append(invoke("cut_leaf","manifold.compile_10d",
                         '{mesh:section_walls,entity_iri:'+q(ASSET+"#axial-compound-control")+'}'))
    execute_vibe(folder,source(blocks,{"axial-compound-control.10d":"cut_leaf"}),"dissection.hmc")
    if not (folder/"preview").exists():
        native(["preview","--asset",folder/"export"/"axial-compound-control.10d","--out",folder/"preview"],folder/"preview.log")
    return folder


def accent_plate(run,attempt,proof):
    from xml.sax.saxutils import escape
    plane=CUTS["axial-compound-region-pick"][1]
    components={scope:section_contours(decode_geometry(attempt/"geometry"/"export"/(scope+".10d")),plane,True)
                for scope in CAVITIES}
    svg=['<svg xmlns="http://www.w3.org/2000/svg" width="1270" height="560" viewBox="0 0 1270 560">',
         f'<metadata>{COPYRIGHT}. {LICENSE} {LICENSE_URI}</metadata>',
         '<rect width="1270" height="560" fill="#faf7ef"/><g font-family="Arial, sans-serif" fill="#292837">']
    def label(s,x,y,size=15):
        svg.append(f'<text x="{x}" y="{y}" font-size="{size}">{escape(s)}</text>')
    label("Selective compound accent on the same exact axial plane",36,48,27)
    label("Right superior lobar bronchus and medial hepatopancreatic duct, paired teaching frame",36,80)
    select={row["name"]:row for row in proof["results"]}
    panels=[
        ("Unaccented exact cuts","open paired exact axial cuts"),
        ("Bronchial wall + ductal lumen","select compound bronchial wall and ductal lumen"),
        ("Both lumina","select both compound lumina"),
    ]
    for j,(title,case) in enumerate(panels):
        x=185+j*420
        label(title,x-135,153,18)
        colors=select[case]["regions"]
        for scope,loops in components.items():
            for row in loops:
                region=2 if row["enclosedPositiveContour"] else 1
                material=colors[scope+":"+str(region)]["material"]
                shade=("#e8a332" if material[:3]==[232,163,50] else "#caac84" if region==1 else "#7f9bad")
                coords=" ".join(f"{x+u*4400:.2f},{320-v*4400:.2f}" for u,v in row["points"])
                svg.append(f'<polygon points="{coords}" fill="{shade}" stroke="#433b48" stroke-width="1.25"/>')
        label("Bronchus",x-117,437)
        label("Ductal crop",x+67,437)
    label("Gold marks only the verified native pick ranges in each action state.",36,499)
    label(f"{COPYRIGHT} · {LICENSE}",36,532,12)
    svg.append("</g></svg>")
    write_text(run/"selective-compound-accent.svg","\n".join(svg)+"\n")


def produce_overlay(run,attempt,sections,detail):
    inputs={}
    records=[]
    def retain(key,kind,path,alias=None):
        alias=alias or key
        inputs.setdefault(alias,(alias,kind,path))
        records.append(f'{{key:{q(key)},kind:{q(kind)},input:{q(alias)}}}')
    primary=attempt/"fields"/"whole"/"export"
    retain(SLUG+".10d","10d",primary/(SLUG+".10d"))
    retain(SLUG+".sdfb","sdfb",primary/(SLUG+".sdfb"))
    retain("authoring/full-native-pair.vibe","vibe",primary.parent/"source.vibe")
    for scope in CAVITIES:
        folder=attempt/"fields"/scope
        retain(section_member(scope),"10d",folder/"export"/section_member(scope))
        retain(scope+".sdfb","sdfb",folder/"export"/(scope+".sdfb"))
        retain(f"authoring/{scope}-local.vibe","vibe",folder/"source.vibe")
    for key,row in sections.items():
        retain(f"sections/{key}.json","json",Path(row["descriptor"]["path"]))
    exact=attempt.parent/"attempt-a"/"typed-descriptors"/"export"/"sections"/"coronal-selective-bronchial-accent.json"
    retain("controls/exact-coronal-open-sleeve.json","json",exact)
    retain("dissection/axial-compound-control.10d","10d",detail/"export"/"axial-compound-control.10d")
    retain("runtime-witness.mjs","text",HERE/"runtime-witness.mjs")
    for key,kind in {
        "element.n3":"n3","element.q42":"q42",SLUG+".n3":"n3",SLUG+".q42":"q42",
        "authorship.n3":"n3","rights/authorship.n3":"n3","partonomy-rules.n3":"n3","manifest.q42.yaml":"yaml",
        "element.shacl.ttl":"ttl","element.shex":"text","species.md":"text","identity.json":"json",
        "actions.vibe":"vibe","literature.n3":"n3","literature.q42":"q42",
        "action-execution-receipt.json":"json","runtime-binding.json":"json",
        "selective-compound-accent.svg":"svg","native-cut-gate.json":"json",
    }.items():
        retain(key,kind,run/key)
    vibe=f'// {COPYRIGHT}\n// {LICENSE} {LICENSE_URI}\nrequires [capability("capability.invoke")];\n'
    vibe+="let mut asset = {files:[\n"+",\n".join(records)+"]};\n"
    execute_vibe(run,vibe,SLUG+".hmc",list(inputs.values()))
    return run/(SLUG+".hmc")


def verify_graphs(run,sections,runtime):
    f=lambda p:f"<{NS}{p}>"
    queries={
        "cavities":f"SELECT ?lumen WHERE {{ <{ASSET}> {f('namedCavity')} ?lumen }}",
        "sections":f"SELECT ?s ?plane ?lumen ?source WHERE {{ ?s {f('planeABCD')} ?plane . ?s {f('intendedLumen')} ?lumen . ?s {f('sourceSHA256')} ?source }}",
        "masks":f"SELECT ?mask WHERE {{ <{ASSET}#axial-two-region-action> {f('regionMask')} ?mask }}",
        "revision":f"SELECT ?rev WHERE {{ <{ASSET}> {f('runtimeRevision')} ?rev }}",
        "triples":"SELECT ?s ?p ?o WHERE { ?s ?p ?o }",
    }
    docs={}
    for stem in ("element",SLUG):
        docs[stem]={key:sorted(sparql(run/f"{stem}.q42",query,run/f"sparql-{stem}-{key}.log"),key=lambda row:json.dumps(row,sort_keys=True))
                    for key,query in queries.items()}
    a=docs["element"]
    expected={(ASSET+"#"+k,numseq(v["plane"]),cavity(v["scope"]),v["source"]["sha256"]) for k,v in sections.items()}
    actual={(row["?s"],row["?plane"],row["?lumen"],row["?source"]) for row in a["sections"]}
    passed=(a==docs[SLUG] and expected==actual and len(a["cavities"])==2 and len(a["masks"])==2 and
            [row["?rev"] for row in a["revision"]]==[runtime["revision"]])
    save(run/"semantic-parity.json",{"parity":passed,"tripleCount":len(a["triples"]),
         "queries":queries,"results":{k:v for k,v in a.items() if k!="triples"},
         "vaults":{k:pin(run/f"{k}.q42") for k in docs}})
    if not passed:
        raise RuntimeError("Action/section graph parity failed")


def verify_primary_cavity_addresses(run):
    path=run/"export"/(SLUG+".10d")
    raw=path.read_bytes()
    off,count=unpack_from("<II",raw,56)
    payload=[]
    for k in range(off,off+24*count,24):
        ofs,length=unpack_from("<II",raw,k+4)
        v=raw[ofs:ofs+length]
        if b"CBLD" in v:
            payload.append(v)
    test={key:cavity(key).encode() in b"".join(payload) and WALLS[key].encode() in b"".join(payload) for key in CAVITIES}
    if not all(test.values()):
        raise RuntimeError("A native primary cavity or exact wall binding is absent")
    return test


def write_handoff(run,attempt,strict,sections,metrics,proof):
    canonical=[p for p in run.rglob("*") if p.is_file() and p.suffix!=".lock" and "strict" not in p.relative_to(run).parts]
    retained=[p for p in attempt.rglob("*") if p.is_file() and p.suffix not in (".hmc",".lock") and "action-execution" not in p.parts]
    paths=sorted(set(canonical+retained+[strict,HERE/"author.py",HERE/"runtime-witness.mjs",
               HERE/"actions.template.vibe",FMA_VAULT,UBERON_VAULT,BRONCHUS_SOURCE,BRONCHUS_HMC,DUCT_SOURCE,DUCT_HMC,
               attempt.parent/"attempt-a/typed-descriptors/export/sections/coronal-selective-bronchial-accent.json"]))
    artifacts=[{"path":p.resolve().as_posix(),"sha256":sha(p)} for p in paths]
    save(HERE/"producer-handoff.json",{
        "schema":"qualia.anatomy.producer-handoff/v1","job":JOB,"assetId":ASSET,"producer":PRODUCER,
        "candidateRun":"canonical","geometryAttempt":attempt.name,"hmc":pin(run/(SLUG+".hmc")),
        "candidateMember":f"outputs/{SLUG}.10d","reopenMatch":sha(strict)==sha(run/(SLUG+".hmc")),
        "meshTriangleCount":metrics["meshTriangles"],"sections":sections,
        "scope":"Executable reference engineering fixture, no clinical decision or deployment authority",
        "typedActionCases":len(proof["results"]),"offlineEvidenceQueries":len(proof["lookupResponses"]),
        "observations":[
            "Both local surfaces trace admitted prior anatomy. The paired scene preserves exactly registered same-coordinate sources. Distal ampullary analytical crop was thickened in attempt B after the earlier signed field leaked across a sampled end margin.",
            "The exact coronal wall-only control and an isolated 11.31° verified bronchial companion are both retained. The exact compound Y = 0 state applies two independent descriptor ranges. The sagittal plane shows the true ampullary contour.",
            "Pinned Vibe VM checker, interpreter and bytecode ran the typed action state machine. Invalid argument primitive checks are host-side. Both evaluator results agreed for every approved and rejected request.",
            "The trusted fixture host verified Ed25519 and ML-DSA-87 signatures before passing a consent result to the typed VM. Invalid scope, wrong side/stage/revision, denied signatures, tamper, expiry and revocation preserved the existing render state without issuing literature requests.",
            "The action host applied selected buffers to actual native section-index ranges, verified unchanged unselected and background bytes, and restored both sections after reset. The contour-derived companion illustrates those exact geometry contours and selected states.",
            "Both literature lookups actually ran in the pinned Synth SPARQL CLI over the local Q42 vault. Each returned two fixed, evidence-grounded primary-study rows. No query was sent for rejected or unadmitted subjects.",
        ],
        "openScope":CAVEATS,"artifacts":artifacts,
    })


def finish(attempt,publish=False):
    run=HERE/"canonical"
    run.mkdir(exist_ok=True)
    geometry_probe(attempt)
    field_review(attempt)
    descriptors=descriptor_pass(attempt)
    sections=native_cut_gate(run,attempt,descriptors)
    proof,binding=stage_runtime(run,attempt,sections)
    detail=dissection(attempt)
    accent_plate(run,attempt,proof)
    confirm_identity(run)
    prepare_overlay(run,sections,binding)
    hmc=produce_overlay(run,attempt,sections,detail)
    core=[SLUG+".10d",SLUG+".sdfb","element.q42",SLUG+".q42","actions.vibe","literature.q42","runtime-witness.mjs"]+[
        section_member(x) for x in CAVITIES]+[f"sections/{name}.json" for name in sections]
    save(run/"bundle-member-verification.json",verify_hmc_members(hmc,run/"export",core))
    metrics=inspect_leaf(run/"export"/(SLUG+".10d"))
    if not all(metrics[key] for key in ("hasHolo","hasSdfb","hasCbld","hasSkl2")) or metrics["hasAref"] or metrics["meshTriangles"]<4500:
        raise RuntimeError(f"Primary 10D did not meet format bar: {metrics}")
    save(run/"primary-address-verification.json",{"bothWallsAndLuminaInCBLD":verify_primary_cavity_addresses(run)})
    verify_graphs(run,sections,binding)
    strict=reopen_overlay(run)
    preview_overlay(run)
    verify_overlay(run)
    validate_overlay(run,metrics)
    if publish:
        write_handoff(run,attempt,strict,sections,metrics,proof)
    print(f"Candidate verified: {hmc}",flush=True)


if __name__=="__main__":
    action=sys.argv[1] if len(sys.argv)>1 else "geometry"
    attempt=HERE/"attempt-b"
    if action in ("finish","publish"):
        finish(attempt,publish=action=="publish")
    else:
        main()

