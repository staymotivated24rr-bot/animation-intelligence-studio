"""Procedural vector artwork and scene-graph playback."""

import math
import re
from hashlib import sha256

from .drawing import CANVASES, arrow, lerp, transparent_color
from .mechanisms import BARRIER_HALF_WIDTH, BLOCK, LARGE_RADIUS, PASS, PORE_RADIUS, SMALL_RADIUS, filter_positions
from .primitives import character, easing, gait

CATALOG = ("landscape", "mountains", "laboratory", "starfield", "trail", "explorer", "tree",
           "terrain", "flow", "orbit", "compare", "diagram", "instrument", "cloud",
           "particle_field", "marker", "grid", "machine", "building", "sphere", "size_filter")
CAPTION_FAMILIES = {"tree": ("Junction", "Left branch", "Dead end", "Right branch", "Goal")}
ACTION_CUES = {
    "choose": r"choose|chooses|follow\w*|tr(?:y|ies)|left",
    "obstacle": r"dead[ -]end|fails?|blocked|ends?",
    "return": r"backtrack\w*|return\w*|retrac\w*|undo\w*|rewind\w*",
    "explore": r"alternative|right|another branch|next branch",
    "arrival": r"reach\w*|goal|solution|exit",
    "rise": r"ris(?:e|es|ing)|lift\w*|ascen\w*",
    "condense": r"condens\w*|cloud\w*|rain\w*",
    "descend": r"descend\w*|sink\w*|leeward",
}


def interpolate(keyframes, time):
    for a, b in zip(keyframes, keyframes[1:]):
        if time <= b["t"]:
            u = max(0, (time-a["t"])/(b["t"]-a["t"]))
            method = b.get("ease", "smooth")
            fraction = u if method == "linear" else easing(u) if method == "smooth" else 1-(1-u)**3
            return tuple(lerp(a.get(key, default), b.get(key, default), fraction)
                         for key, default in [("x",0),("y",0),("scale",1),("angle",0)])
    last = keyframes[-1]
    return last["x"], last["y"], last.get("scale",1), last.get("angle",0)


def world_transform(graph, time, action=None):
    transforms = {}
    for actor in graph["actors"]:
        clock = action if action is not None and actor.get("role") == "demonstrator" else time
        x, y, scale, angle = interpolate(actor["keyframes"], clock)
        if actor.get("parent"):
            px, py, parent_scale, parent_angle = transforms[actor["parent"]]
            rotation = math.radians(parent_angle)
            dx = x*math.cos(rotation)-y*math.sin(rotation)
            dy = x*math.sin(rotation)+y*math.cos(rotation)
            x, y, scale, angle = px+dx*parent_scale, py+dy*parent_scale, scale*parent_scale, angle+parent_angle
        transforms[actor["id"]] = (x,y,scale,angle)
    return transforms


def action_progress(scene, seconds, cue=None, emphasis=.5):
    speech = scene.get("speech", [])
    start = scene["start"]
    end = start + scene["duration"]
    if speech:
        start, end = speech[0]["start"], speech[-1]["end"]
        if cue:
            for phrase in speech:
                match = cue.search(phrase["text"])
                if match:
                    start, end = phrase["start"], phrase["end"]
                    # A phrase has measured boundaries. The cue's position inside it is estimated.
                    start += (end-start) * min(.65, match.start() / max(1, len(phrase["text"])))
                    break
    start -= scene["start"]
    end -= scene["start"]
    end = min(scene["duration"], end + (end-start) * (.12 - .24 * emphasis))
    return max(0, min(1, (seconds-start)/max(.04, end-start)))


def guide_distance(keyframes, progress):
    distance = 0
    direction = 1
    position = interpolate(keyframes, progress)[0]
    for a, b in zip(keyframes, keyframes[1:]):
        dx = b["x"] - a["x"]
        if dx:
            direction = -1 if dx < 0 else 1
        if progress <= b["t"]:
            return distance + abs(position-a["x"]), direction == -1
        distance += abs(dx)
    return distance, direction == -1


def safe_label(label, length=28):
    return " ".join(str(label).split())[:length]


def caption_title(scene, width):
    fitted = scene.get("fitted_title")
    if fitted:
        return fitted["text"], fitted["size"]
    return safe_label(scene["title"], 62 if width > 600 else 43), min(25, width * .032)


def scene_style(scene, plan):
    controls = scene.get("controls", {})
    return {
        "camera": controls.get("camera", .30), "depth": controls.get("depth", .30),
        "stride": controls.get("stride", 1), "framing": controls.get("framing", .47),
        "travel": controls.get("travel", .42), "process": controls.get("process", .42),
        "reveal": controls.get("reveal", .45), "geometry": controls.get("geometry", .35),
        "expression": controls.get("expression", .35), "particles": controls.get("particles", .24),
        "stretch": controls.get("stretch", .18),
        "object_ease": controls.get("object_ease", 0),
    }


def ink(theme, key="text"):
    return theme[key]


def box(cmd, x, y, w, h, radius, fill, stroke=None, weight=1):
    cmd.append(("rect", x,y,w,h,radius,fill,stroke or fill,weight))


def circle(cmd,x,y,r,fill,stroke=None,weight=1):
    if r > .1:
        cmd.append(("circle",x,y,r,fill,stroke or fill,weight))


def line(cmd,a,b,color,weight=2):
    cmd.append(("line",*a,*b,color,weight))


def text(cmd,x,y,value,size,color,align="center"):
    if value:
        cmd.append(("text",x,y,safe_label(value,65),size,color,align))


def hill(cmd,w,h,shift,vert,color,profile):
    points = [(w*x+shift,h*(y+vert)) for x,y in profile]
    cmd.append(("polygon",[(-w,h),(w*2,h),*reversed(points)],color,color,1))


def environment(cmd, asset, w, h, shift, theme, lighting, depth):
    air = {"dawn":"#395d6c","laboratory":"#21445b","twilight":"#282a51"}[lighting]
    # The bands form an editable gradient in the exported vector drawing.
    for band in range(18):
        box(cmd, 0,band*h/18,w,h/18+1,0,
            transparent_color(theme["background"],air,(band/17)**1.15*.76))
    if asset in {"landscape","mountains"}:
        circle(cmd,w*.75+shift*.15,h*.23,min(w,h)*.12,"#dcb68a" if lighting=="dawn" else "#917994")
        profile = [(-1,.67),(0,.57),(.16,.46),(.35,.57),(.52,.39),(.74,.58),(1,.41),(2,.62)]
        hill(cmd,w,h,shift*(.28+depth*.26),.01,"#3b5967",profile)
        hill(cmd,w,h,shift*(.53+depth*.43),.12,"#263f4a",profile)
        hill(cmd,w,h,shift*(.72+depth*.66),.24,"#1d3436",profile)
    elif asset == "starfield":
        for i in range(61):
            x = (i*.6180339887*w + shift*.13) % w
            y = ((i*i*.071) % .91)*h
            circle(cmd,x,y,1+(i%3)*.35,["#f0d6ad","#7e91b1","#c3b7cb"][i%3])
    else:
        for i in range(13):
            x = ((i/12)*w + shift*.19) % w
            line(cmd,(x,h*.18),(x,h*.78),"#2b4353",1)
        for i in range(6):
            y = h*(.24+i*.095)
            line(cmd,(0,y),(w,y),"#263f51",1)


def explorer(cmd,x,y,scale,phase,asset,travel,style,theme,reverse=False,action=None):
    direction = -1 if reverse else 1
    if asset in {"walk","run"}:
        stride = style["stride"]
        period,length=(.70,100) if asset=="run" else (1.05,66)
        virtual = abs(travel)/max(.1,scale)*period/(length*stride)
        pose = gait(virtual,asset,stride_scale=stride)
    else:
        pose = character(phase,"jump" if asset=="jump" else "static")
        if asset != "jump":
            pose["hip"] = (0, 71 - 2 * math.sin(phase * math.tau / 1.55))
    hip = pose["hip"]
    motion_x = hip[0]
    def p(dx,dy):
        return x+direction*(dx-motion_x)*scale,y+(dy-158)*scale
    head = p(motion_x+6, hip[1]-65)
    circle(cmd,x,y+2,27*scale,"#233a42")
    for index,(knee,foot,planted) in enumerate(pose["feet"]):
        color = "#41616e" if index == 0 else "#588690"
        ankles = p(*foot)
        line(cmd,p(*hip),p(*knee),color,14*scale)
        line(cmd,p(*knee),ankles,color,12*scale)
        box(cmd,ankles[0]-5*scale,ankles[1]-8*scale,22*scale,8*scale,3*scale,"#d2a978")
    torso = p(motion_x,hip[1]-33)
    box(cmd,torso[0]-21*scale,torso[1]-15*scale,44*scale,47*scale,11*scale,"#bf825d","#edb480",2)
    box(cmd,torso[0]-27*scale,torso[1]-9*scale,13*scale,31*scale,4*scale,"#496674")
    line(cmd,(torso[0]-16*scale,torso[1]+18*scale),(torso[0]+17*scale,torso[1]+18*scale),"#704e49",3*scale)
    if action is not None and asset in {"point", "think", "react", "celebrate"}:
        lift = math.sin(math.pi * action) ** .65
        reach = 10 + 29 * lift + 2 * math.sin(phase * math.tau / 1.4)
        height = lerp(24, {"point": -13, "think": -28, "react": -34, "celebrate": -50}[asset], lift)
    else:
        swing = virtual / period if asset in {"walk", "run"} else phase
        reach = 38 if asset in {"point","celebrate","react"} else 14+math.sin(swing*math.tau)*12
        height = {"point":-7,"celebrate":-45,"react":-24}.get(asset,20)
    elbow=(torso[0]+direction*reach*.56*scale,torso[1]+12*scale)
    hand=(torso[0]+direction*reach*scale,torso[1]+height*scale)
    line(cmd,torso,elbow,"#edb480",10*scale)
    line(cmd,elbow,hand,"#edb480",9*scale)
    circle(cmd,*hand,5*scale,"#f7d1a0")
    circle(cmd,*head,24*scale,"#273640","#cc956d",3)
    circle(cmd,head[0]+direction*4*scale,head[1]+1*scale,17*scale,"#e2c2a4")
    lid = phase % 1.9 < (.12 if asset=="blink" else .045)+style["expression"]*.10
    for side in (-1, 1):
        eye_x=head[0]+direction*4*scale+side*5*scale
        if lid:
            line(cmd,(eye_x-2*scale,head[1]),(eye_x+2*scale,head[1]),"#283843",2*scale)
        else:
            circle(cmd,eye_x,head[1],1.9*scale,"#283843")
    line(cmd,(head[0]+direction*4*scale,head[1]+8*scale),
         (head[0]+direction*10*scale,head[1]+7*scale),"#83544f",2*scale)


def tree(cmd,x,y,size,time,scene,style,theme,reveal=1):
    positions = {name:(x+size*a,y+size*b) for name,a,b in
                 [("junction",0,-.42),("left",-.31,-.04),("dead",-.48,.37),("right",.31,-.04),("goal",.46,.37)]}
    route = scene["diagram"].get("semantic",{}).get("route",["junction"])
    connections = [("junction","left"),("left","dead"),("junction","right"),("right","goal")]
    for index,(a,b) in enumerate(connections):
        amount=min(1,max(0,reveal*2.6-index*.32))
        start=positions[a]
        stop=tuple(lerp(p,q,amount) for p,q in zip(start,positions[b]))
        if amount:
            line(cmd,start,stop,"#b18d6f",max(2,size*.018))
            line(cmd,start,stop,"#473c40",max(1,size*.005))
    for i,(name,pos) in enumerate(positions.items()):
        color = "#da987e" if name == "dead" else "#c5de99" if name == "goal" else "#eed1b2"
        radius = size*(.047+.022*style["geometry"])
        scale=1 if i==0 else min(1,max(0,reveal*3-i*.4))
        if scale>0:
            circle(cmd,*pos,radius*scale,"#253745",color,2)
        if scale>.65:
            text(cmd,pos[0],pos[1]+radius+size*.055,CAPTION_FAMILIES["tree"][i],max(8,min(18,size*.054)),ink(theme))
    progress = time
    segments = max(1,len(route)-1)
    i = min(segments-1,int(progress*segments))
    t = easing(progress*segments-i)
    a,b = positions.get(route[i],positions["junction"]), positions.get(route[min(i+1,len(route)-1)],positions["junction"])
    position = (lerp(a[0],b[0],t),lerp(a[1],b[1],t))
    for n in range(i):
        if route[n] in positions and route[n+1] in positions:
            line(cmd,positions[route[n]],positions[route[n+1]],theme["accent"],max(2,size*.011))
    if scene.get("intent") == "recap" and route[-1] == "goal":
        line(cmd, positions["junction"], positions["right"], theme["accent"], max(2, size*.011))
        line(cmd, positions["right"], positions["goal"], theme["accent"], max(2, size*.011))
    if a != b:
        arrow(cmd,a,position,theme["accent"],max(2,size*.014))
    circle(cmd,*position,max(4,size*.038),theme["accent"],"#fff0cc",3)


def terrain(cmd,x,y,size,time,scene,style,theme):
    s = size
    vertices = [(x-s*.58,y+s*.30),(x-s*.39,y+s*.18),(x-s*.13,y-s*.04),(x+s*.07,y-s*.36),
                (x+s*.22,y-s*.15),(x+s*.39,y+s*.20),(x+s*.60,y+s*.30)]
    cmd.append(("polygon",vertices,"#487269","#8aa079",2))
    cmd.append(("polygon",[(x-s*.07,y-s*.14),(x+s*.07,y-s*.36),(x+s*.22,y-s*.15),(x+s*.10,y-s*.20)],
                "#d1d7c0","#d1d7c0",1))
    for idx,point in enumerate(vertices[1:-1],1):
        line(cmd,point,(x+s*.22,y+s*.30),"#355c56",1)
    states = [(x-s*.48,y+s*.01),(x-s*.20,y-s*.18),(x-s*.02,y-s*.44),(x+s*.43,y+.04*s)]
    data = scene["diagram"].get("semantic",{})
    a,b = int(data.get("from",0)),int(data.get("to",0))
    phase = easing(time)
    start,end = states[a],states[b]
    cloud=(lerp(start[0],end[0],phase),lerp(start[1],end[1],phase))
    for i in range(3):
        a_point=(cloud[0]-s*(.18+i*.035),cloud[1]+s*(.025+i*.032))
        b_point=(cloud[0]-s*(.07+i*.035),cloud[1]+s*(.025+i*.032)-s*.03)
        arrow(cmd,a_point,b_point,"#d1e3dc",1.6)
    if b in (1,2) or a==2:
        for dx,dy,r in [(-.04,.0,.06),(.02,-.017,.072),(.08,.008,.048)]:
            circle(cmd,cloud[0]+dx*s,cloud[1]+dy*s,r*s,"#cededb")
    if b == 2 and phase > .32:
        for i in range(18):
            q=(time*4+i*.171)%1
            x0=cloud[0]+s*(i%8-5)*.018-q*s*.08
            y0=cloud[1]+s*(.07+q*.19)
            line(cmd,(x0,y0),(x0-s*.009,y0+s*.023),"#9bcee0",1.8)
    text(cmd,x-s*.39,y+s*.36,"Windward",min(18,s*.05),ink(theme))
    text(cmd,x+s*.39,y+s*.36,"Leeward",min(18,s*.05),ink(theme))


def relation(cmd,asset,x,y,size,time,scene,style,theme):
    labels = scene["diagram"].get("semantic",{}).get("labels",[])[:4]
    if asset=="orbit":
        circle(cmd,x,y,size*.31,None,"#738494",2)
        circle(cmd,x,y,size*.095,theme["accent"])
        angle=time*math.tau*(.8+style["travel"])
        circle(cmd,x+size*.31*math.cos(angle),y+size*.31*math.sin(angle),size*.052,theme["secondary"],"#e9f1dd",2)
        return
    if asset=="diagram" and "semantic" not in scene["diagram"]:
        from .drawing import arrays, cycle, graph, grids, table

        diagram = scene["diagram"]
        kind = diagram["kind"]
        area = x-size*.49,y-size*.37,size*.98,size*.74
        if kind in {"graph","architecture"}:
            from .primitives import FOCUS_BASE
            graph(cmd,diagram,FOCUS_BASE,area,theme,time*scene["duration"])
        elif kind=="arrays":
            arrays(cmd,diagram,area,theme,time)
        elif kind=="grids":
            grids(cmd,diagram,area,theme,time)
        elif kind in {"table","matrix","derivation"}:
            table(cmd,diagram,area,theme)
        elif kind=="cycle":
            cycle(cmd,diagram,area,theme)
        return
    labels = labels or ["Input","Change","Result"]
    if len(labels) == 1:
        labels = [labels[0], "Observed change"]
    count = len(labels)
    vertices = [(x+size*(i/(count-1)-.5)*.83,y+size*.03*math.sin(i*2)) for i in range(count)]
    for a,b in zip(vertices, vertices[1:]):
        arrow(cmd,a,b,"#7393a2",max(1.4,size*.009))
    progress = min(1, time / (1.12 - style["travel"] * .26)) * (count - 1)
    segment = min(count - 2, int(progress))
    travel = progress - segment
    travel = lerp(travel, travel*travel*(3-2*travel), style["object_ease"])
    for i,(a,b) in enumerate(vertices):
        reveal = min(1,max(0,(time + .18 - i*.12)/max(.1,style["reveal"]*.48)))
        if reveal <= 0:
            continue
        r = size*(.058+.015*style["geometry"]+(i*.014 if asset=="compare" else 0))*reveal
        r *= 1+style["stretch"]*.10*math.sin(time*math.tau+i)
        circle(cmd,a,b,r,"#446878" if i%2==0 else "#659185","#e2b991",2)
        text(cmd,a,b+r+size*.07,safe_label(labels[i],18),max(7,min(14,size*.037)),ink(theme))
    a,b = vertices[segment:segment+2]
    circle(cmd,lerp(a[0],b[0],travel),lerp(a[1],b[1],travel),size*.022,theme["accent"],"#fff0cc",1)


def cinematic_commands(plan, scene, seconds):
    w,h=CANVASES[plan["aspect"]]
    scene_graph=scene["graph"]
    u=max(0,min(1,seconds/scene["duration"]))
    style=scene_style(scene,plan)
    asset_names = {actor["asset"] for actor in scene_graph["actors"]}
    cue = ACTION_CUES.get(scene.get("intent"), r"transfers?|flows?|moves?|travels?|orbits?|splits?|changes?")
    emphasis = style["reveal"] if "tree" in asset_names else style["process"]
    action = action_progress(scene, seconds, re.compile(rf"\b(?:{cue})\b", re.I), emphasis)
    cx,cy,zoom,_=interpolate(scene_graph["camera"],u)
    camera_scale = .55+style["camera"]*2.3
    zoom = 1+(zoom-1)*camera_scale
    camera_shift=-w*cx*camera_scale
    world=world_transform(scene_graph,u,action)
    theme=plan["theme"]
    commands=[]
    lighting=scene_graph["lighting"]
    order = {"background": 0, "stage": 1, "foreground": 2}
    for actor in sorted(scene_graph["actors"],key=lambda item:(order[item["layer"]],item["depth"])):
        if not actor.get("entry",0) <= u <= actor.get("exit",1):
            continue
        nx,ny,scale,angle=world[actor["id"]]
        asset=actor["asset"]
        d=actor["depth"]
        perspective = (.58+style["depth"]*d) if d else .18
        if actor["motion"]=="pulse":
            scale*=1+.08*math.sin(u*math.tau)
        if actor["motion"]=="turn":
            angle+=18*math.sin(u*math.tau)
        size=actor["size"]*min(w,h)*scale*zoom
        x=w*(.5+(nx-.5)*zoom)+camera_shift*perspective
        y=h*(.5+(ny-.5-cy*camera_scale)*zoom)
        mark=len(commands)
        if asset in {"landscape","mountains","laboratory","starfield"}:
            environment(commands,asset,w,h,camera_shift,theme,lighting,style["depth"])
        elif asset=="trail":
            cmd_y=y+h*.015
            commands.append(("polygon",[(-w,cmd_y+10),(w*.42,cmd_y-10),(w*2,cmd_y+10),(w*2,h),(-w,h)],
                             "#263b42","#4d5f69",1))
            for i in range(16):
                x0=((i+.4)*w/15+camera_shift*(1+style["depth"]))%w
                line(commands,(x0,cmd_y+10),(min(w,x0+20),cmd_y+7),"#51615c",1.2)
        elif asset=="explorer":
            start=actor["keyframes"][0]["x"]
            displacement=(nx-start)*w*zoom
            demonstrator = actor.get("role") == "demonstrator"
            reverse = actor["keyframes"][-1]["x"] < start
            if demonstrator and actor["motion"] in {"walk", "run"}:
                distance, reverse = guide_distance(actor["keyframes"], action)
                displacement = distance*w*zoom
            explorer(commands,x,y,size/158,seconds,actor["motion"],displacement,
                     style,theme,reverse,action if demonstrator else None)
        elif asset == "size_filter":
            subject_w = min(w*.72, h*.94, size*1.42)
            framing = (style["framing"]-.47)*w*.32
            fitted_x = min(w-subject_w*.55, max(subject_w*.55, x+framing))
            small_time = action_progress(scene, seconds, PASS, style["process"])
            large_time = action_progress(scene, seconds, BLOCK, style["process"])
            size_filter(commands, fitted_x, y, subject_w, action, scene, style, small_time, large_time)
        elif asset in {"tree","terrain","flow","diagram","orbit","compare"}:
            subject_w=min(w*.55,size*1.37,h*.62)
            offset=(style["framing"]-.47)*w*.35
            x=min(w-subject_w*.55, max(subject_w*.55, x+offset))
            y=min(h*.84-subject_w*.47,max(h*.18+subject_w*.53,y))
            reveal=1 if actor.get("mask")!="progressive" or scene["ordinal"]>1 else min(1,.4+u*4)
            if asset == "tree":
                tree(commands,x,y,subject_w,action,scene,style,theme,reveal)
            elif asset == "terrain":
                terrain(commands,x,y,subject_w,action,scene,style,theme)
            else:
                relation(commands,asset,x,y,subject_w,action,scene,style,theme)
        elif asset=="particle_field":
            for i in range(round(5+style["particles"]*26)):
                px=(i*.173*w+(u*35+camera_shift)*d)%w
                py=h*(.26+(i*.537)% .53)+4*math.sin(i+u*5)
                circle(commands,px,py,1+(i%3)*.38, "#7b989d" if i%3 else "#d0af8d")
        elif asset=="instrument":
            box(commands,x-size*.36,y-size*.22,size*.72,size*.44,3,"#dca879","#f2d0a1",1)
        else:
            circle(commands,x,y,size*.18,"#88aa9e","#e3c696",2)
        if angle and actor["layer"]=="stage":
            commands[mark:]=rotate_commands(commands[mark:],x,y,angle)
    safe = min(w,h)*.046
    box(commands,safe*.65,safe*.65,w-safe*1.3,max(46,h*.13),8,"#162632")
    text(commands,safe*1.3,safe*1.25,safe_label(plan["title"].upper(),40),min(11,w*.026),"#b7c3bb","left")
    caption, caption_size = caption_title(scene, w)
    text(commands,safe*1.3,safe*1.98,caption,caption_size,"#f6e7d3","left")
    text(commands,w-safe*1.15,safe*1.25,f"{scene['ordinal']:02d}",min(12,w*.028),"#dbb695","right")
    return commands


def size_filter(cmd, x, y, size, time, scene, style, small_time=None, large_time=None):
    semantic = scene.get("diagram", {}).get("semantic", {})
    phase = semantic.get("filter_phase", "setup")
    small, _ = filter_positions(phase, time if small_time is None else small_time,
                                semantic.get("small_crossed", False), semantic.get("large_stopped", False))
    _, large = filter_positions(phase, time if large_time is None else large_time,
                                semantic.get("small_crossed", False), semantic.get("large_stopped", False))
    a, b = y - size * .115, y + size * .14
    pore = size * PORE_RADIUS
    half = size * BARRIER_HALF_WIDTH
    top, bottom = y - size * .245, y + size * .265
    box(cmd, x - size*.49, top, size*.98, bottom-top, size*.048, "#152f39", "#719892", 2)
    box(cmd, x + half, top + 2, size*.46, bottom-top-4, size*.04, "#25434a")
    line(cmd, (x-size*.45, (a+b)/2), (x+size*.45, (a+b)/2), "#365d60", 1)
    for head, tail in ((top, a-pore), (a+pore, b-pore), (b+pore, bottom)):
        box(cmd, x-half, head, 2*half, tail-head, 2, "#a99a7b", "#eed5a4", 1)
    small_x, large_x = x + small*size, x + large*size
    circle(cmd, small_x, a, size*SMALL_RADIUS, "#85d9c2", "#d4f4df", 1.5)
    circle(cmd, large_x, b, size*LARGE_RADIUS, "#d48f54", "#ffe7bd", 2)
    circle(cmd, large_x, b, size*.020, "#804d32")
    if phase == "setup":
        end = a - pore + 2*pore*time
        line(cmd, (x + half*1.8, a-pore), (x + half*1.8, end), "#aef2d9", 2.5)
    elif phase == "separate" and semantic.get("small_crossed") and semantic.get("large_stopped"):
        length = size*.15*time
        line(cmd, (small_x-length/2,a+size*.06), (small_x+length/2,a+size*.06), "#aef2d9", 2.5)
        line(cmd, (large_x-length/2,b+size*.10), (large_x+length/2,b+size*.10), "#ffe7bd", 2.5)
    label_size = max(8, min(15, size*.049))
    text(cmd, x, top-size*.09, "Porous barrier", label_size, "#f6e7d3")
    text(cmd, x-size*.27, bottom+size*.09, "Feed", label_size, "#c2d5ca")
    text(cmd, x+size*.27, bottom+size*.09, "Passed through", label_size, "#c2d5ca")


def rotate_commands(commands, x, y, angle):
    theta=math.radians(angle)
    cos,sin=math.cos(theta),math.sin(theta)
    def point(a,b):
        return x+(a-x)*cos-(b-y)*sin,y+(a-x)*sin+(b-y)*cos
    result=[]
    for kind,*items in commands:
        if kind in {"circle","text"}:
            result.append((kind,*point(*items[:2]),*items[2:]))
        elif kind=="line":
            result.append((kind,*point(*items[:2]),*point(*items[2:4]),*items[4:]))
        elif kind=="polygon":
            result.append((kind,[point(*p) for p in items[0]],*items[1:]))
        else:
            a,b,w,h,r,fill,stroke,weight=items
            result.append(("polygon",[point(a,b),point(a+w,b),point(a+w,b+h),point(a,b+h)],fill,stroke,weight))
    return result


def graph_checks(scene, plan):
    graph=scene.get("graph")
    if not graph:
        return {}
    first=world_transform(graph,0)
    last=world_transform(graph,1)
    moving = [actor["id"] for actor in graph["actors"] if first[actor["id"]] != last[actor["id"]]]
    checks={"world_actors":list(first),"keyframed_actors": moving,
            "camera_moves": any(interpolate(graph["camera"], frame["t"]) != interpolate(graph["camera"], 0)
                                for frame in graph["camera"][1:]),
            "persistent_actor_ids":len(first)==len(graph["actors"])}
    if any(actor["motion"]=="walk" for actor in graph["actors"]):
        style=scene_style(scene,plan)
        a,b=gait(.12,stride_scale=style["stride"]),gait(.23,stride_scale=style["stride"])
        checks["planted_foot_delta"] = math.dist(a["feet"][0][1],b["feet"][0][1])
        checks["leg_length_error"] = max(abs(math.dist(a["hip"], knee)-53)
                                         for knee,foot,plant in a["feet"])
    return checks


def fingerprint(plan, scene, frames, quality, renderer):
    import json

    keep={key:plan[key] for key in ("schema","title","aspect","theme","fps","duration","focus")}
    previous = plan["scenes"][scene["ordinal"]-2] if scene.get("graph") and scene["ordinal"]>1 else None
    return sha256(json.dumps([4,keep,scene,previous,frames,quality,renderer],sort_keys=True).encode()).hexdigest()[:20]
