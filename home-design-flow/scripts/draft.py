"""Portable first draft. Python 3.10+, standard library only."""
import json, math, argparse
from pathlib import Path
from html import escape

def validate(p, model=False):
    if p.get("units") not in ("mm","unknown"):
        raise ValueError("units must be mm or unknown")
    if not p.get("walls"):
        raise ValueError("No walls")
    lengths,used={},set()
    for w in p["walls"]:
        a,b=w["start"],w["end"]
        if len(a)!=2 or len(b)!=2 or not all(map(math.isfinite, [*a,*b,w["thickness"]])):
            raise ValueError("Invalid XY or thickness")
        length=math.dist(a,b)
        if w["id"] in lengths or length<=0 or w["thickness"]<=0:
            raise ValueError("Duplicate or invalid wall "+w["id"])
        lengths[w["id"]]=length
    d=p.get("defaults",{})
    H=d.get("wall_height",2800)
    for obj in [*p["walls"], *p.get("openings",[])]:
        for k,v in obj.items():
            if k.endswith("_status") and v not in ("read","confirmed","estimated","calc","doubtful"):
                raise ValueError("Invalid measurement status "+k)
    spans={}
    for o in p.get("openings",[]):
        a=o["offset"]
        b=a+o["width"]
        k=o["wall"]
        if o["id"] in used or o["type"] not in ("door","window","opening") or not (0<=a<b<=lengths.get(k,-1)+1e-6):
            raise ValueError("Invalid opening "+o["id"])
        used.add(o["id"])
        if any(l<b and a<r for l,r in spans.setdefault(k,[])):
            raise ValueError("Overlapping opening "+o["id"])
        spans[k].append((a,b))
        if model:
            win=o["type"]=="window"
            sill=o.get("sill",d.get("window_sill",900) if win else 0)
            head=o.get("head",d.get("window_head",2400) if win else d.get("door_head",2100))
            if not 0<=sill<head<=H:
                raise ValueError("Invalid height "+o["id"])
    if model:
        for r in p["rooms"]:
            poly=r["polygon"]
            if len(poly)<3 or not all(len(pt)==2 and all(map(math.isfinite,pt)) for pt in poly) or not sum(a[0]*b[1]-a[1]*b[0] for a,b in zip(poly,poly[1:]+poly[:1])):
                raise ValueError("Invalid room polygon")

def draft(p,out):
    validate(p)
    mm=p["units"]=="mm"
    walls=p["walls"]
    xs,ys=zip(*(pt for w in walls for pt in (w["start"],w["end"])))
    x0,x1,y0,y1=min(xs),max(xs),min(ys),max(ys)
    span=max(x1-x0,y1-y0)
    size=span/52
    lines=[]
    def pair(*args):
        lines.extend(map(str,args))
    pair(0,"SECTION",2,"HEADER",9,"$ACADVER",1,"AC1015",9,"$INSUNITS",70,4 if mm else 0,0,"ENDSEC")
    colors={"WALL":7,"OPENING":5,"ESTIMATE":30,"NOTE":3}
    pair(0,"SECTION",2,"TABLES",0,"TABLE",2,"LAYER",5,"11",100,"AcDbSymbolTable",70,4)
    for i,(layer,c) in enumerate(colors.items(), start=20):
        pair(0,"LAYER",5,str(i),330,"11",100,"AcDbSymbolTableRecord",100,"AcDbLayerTableRecord",2,layer,70,0,62,c,6,"CONTINUOUS")
    pair(0,"ENDTAB",0,"ENDSEC",0,"SECTION",2,"ENTITIES")
    width=span+size*18+max(w["thickness"] for w in walls)
    top=(y0+y1+width)/2
    minx=x0-(width-x1+x0)/2
    svg=[f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="{minx} {-top} {width} {width}" width="1100" height="1100">',
         f'<rect x="{minx}" y="{-top}" width="{width}" height="{width}" fill="white"/>',
         f'<g font-family="Segoe UI,Microsoft YaHei,sans-serif" font-size="{size}">']
    def line(a,b,layer):
        col={"WALL":"#233c47","OPENING":"#047d91","ESTIMATE":"#d66a19"}[layer]
        pair(0,"LINE",100,"AcDbEntity",8,layer,100,"AcDbLine",10,a[0],20,a[1],30,0,11,b[0],21,b[1],31,0)
        dash=f' stroke-dasharray="{size*.55} {size*.27}"' if layer=="ESTIMATE" else ''
        svg.append(f'<line x1="{a[0]}" y1="{-a[1]}" x2="{b[0]}" y2="{-b[1]}" stroke="{col}" stroke-width="{size*.11}"{dash}/>')
    def label(x,y,text,c="#183f4e",anchor="middle",angle=0):
        safe=str(text).encode("ascii","backslashreplace").decode().replace("\r"," ").replace("\n"," ")
        pair(0,"TEXT",100,"AcDbEntity",8,"NOTE",100,"AcDbText",10,x,20,y,30,0,40,size*.7,1,safe,50,angle,72,int(anchor=="middle"),11,x,21,y,31,0,100,"AcDbText")
        svg.append(f'<text transform="rotate({-angle} {x} {-y})" x="{x}" y="{-y}" text-anchor="{anchor}" fill="{c}">{escape(str(text))}</text>')
    label(minx+size*2,top-size*3,"DRAFT  /  NOT FOR CONSTRUCTION  /  "+("mm" if mm else "NO SCALE"),anchor="start")
    label(minx+size*2,top-width+size*3,"~ estimate     + calculated     ? doubtful     CL centerline",anchor="start")
    def prefix(r,keys):
        sts=[r.get(k+"_status","estimated") for k in keys]
        if not mm:return "~"
        return next((m for k,m in (("doubtful","?"),("estimated","~"),("calc","+")) if k in sts),"")
    for w in walls:
        x,y=w["start"]
        dx,dy=w["end"][0]-x,w["end"][1]-y
        L=math.hypot(dx,dy)
        h=w["thickness"]/2
        def pt(a,b=0):
            return x+(a*dx-b*dy)/L,y+(a*dy+b*dx)/L
        angle=(math.degrees(math.atan2(dy,dx))+90)%180-90
        mark=prefix(w,["position","thickness"])
        layer="ESTIMATE" if mark in ("~","?") else "WALL"
        def block(a,b):
            if b<=a:return
            ring=[pt(a,-h),pt(b,-h),pt(b,h),pt(a,h)]
            for s,t in zip(ring,ring[1:]+ring[:1]):line(s,t,layer)
        extension=h if w.get("exterior") and not w.get("free_end") else 0
        cursor=-extension
        for o in sorted((o for o in p.get("openings",[]) if o["wall"]==w["id"]),key=lambda o:o["offset"]):
            a=o["offset"]
            b=a+o["width"]
            block(cursor,a)
            m=prefix(o,["offset","width"])
            for side in ([-h/3,h/3] if o["type"]=="window" else [0]):
                line(pt(a,side),pt(b,side),"ESTIMATE" if m in ("~","?") else "OPENING")
            label(*pt((a+b)/2,h+1.25*size),str(o["id"])+(f' {prefix(o,["width"])}{o["width"]:g}' if mm else ""),"#047d91",angle=angle)
            cursor=b
        block(cursor,L+extension)
        label(*pt(L/2,-h-1.6*size),str(w["id"])+(f" CL {mark}{L:.1f}" if mm else ""),angle=angle)
    pair(0,"ENDSEC",0,"EOF")
    svg.append("</g></svg>")
    out.mkdir(parents=True,exist_ok=False)
    (out/"draft.dxf").write_bytes(("\r\n".join(lines)+"\r\n").encode("ascii"))
    (out/"preview.svg").write_text("\n".join(svg),encoding="utf-8")
    (out/"plan.json").write_text(json.dumps(p,ensure_ascii=False,indent=2),encoding="utf-8")
    print("Draft only:",out,"units:",p["units"])
if __name__=="__main__":
    ap=argparse.ArgumentParser()
    ap.add_argument("plan",type=Path)
    ap.add_argument("--out",required=True,type=Path)
    args=ap.parse_args()
    draft(json.loads(args.plan.read_text(encoding="utf-8-sig")),args.out)
