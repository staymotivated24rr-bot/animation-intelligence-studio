"""Export real scene poses as original, editable SVG drawings."""

from html import escape

from .drawing import CANVASES, drawing


def svg_frame(plan,scene):
    width,height=CANVASES[plan["aspect"]]
    content=[f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {width} {height}">']
    for kind,*args in drawing(plan,scene,scene["duration"]*.52):
        if kind=="line":
            x,y,a,b,color,weight=args
            content.append(f'<line x1="{x:.2f}" y1="{y:.2f}" x2="{a:.2f}" y2="{b:.2f}" stroke="{color}" stroke-width="{weight}"/>')
        elif kind=="circle":
            x,y,r,fill,stroke,weight=args
            content.append(f'<circle cx="{x:.2f}" cy="{y:.2f}" r="{r:.2f}" fill="{fill or "none"}" stroke="{stroke}" stroke-width="{weight}"/>')
        elif kind=="rect":
            x,y,w,h,r,fill,stroke,weight=args
            content.append(f'<rect x="{x:.2f}" y="{y:.2f}" width="{w:.2f}" height="{h:.2f}" rx="{r:.2f}" fill="{fill or "none"}" stroke="{stroke}" stroke-width="{weight}"/>')
        elif kind=="polygon":
            points,fill,stroke,weight=args
            coords=" ".join(f"{x:.2f},{y:.2f}" for x,y in points)
            content.append(f'<polygon points="{coords}" fill="{fill or "none"}" stroke="{stroke}" stroke-width="{weight}"/>')
        elif kind=="text":
            x,y,label,size,color,align=args
            anchor={"left":"start","center":"middle","right":"end"}[align]
            content.append(f'<text x="{x:.2f}" y="{y:.2f}" fill="{color}" text-anchor="{anchor}" font-family="sans-serif" '
                           f'dominant-baseline="middle" font-size="{size}">{escape(str(label))}</text>')
    return "\n".join([*content,"</svg>"])
