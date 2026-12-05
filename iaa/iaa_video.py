"""Pairwise IAA for CVAT video XML. See README for metric contract."""
import argparse, csv, itertools, re, json, hashlib
from collections import Counter, defaultdict
from pathlib import Path
import xml.etree.ElementTree as ET
import numpy as np
from scipy.optimize import linear_sum_assignment
from shapely.geometry import Polygon, LineString, box
from shapely import make_valid

CLASSES = dict(lane='polyline', drivable='polygon', traffic_light='box', traffic_sign='box', crosswalk='polygon')
ATTR = dict(lane=['style','color','position','kind'], drivable=['area_type'], traffic_light=['color','type','facing'], traffic_sign=['group','facing'], crosswalk=[])

def coords(e):
    if e.tag=='box': return np.array([[float(e.get('xtl')),float(e.get('ytl'))],[float(e.get('xbr')),float(e.get('ybr'))]])
    return np.array([[float(v) for v in p.split(',')] for p in e.get('points').split(';')])

def resample(p,n,closed=False):
    if closed: p=np.vstack([p,p[0]])
    d=np.r_[0,np.cumsum(np.linalg.norm(np.diff(p,axis=0),axis=1))]
    if d[-1]==0: return np.repeat(p[:1],n,axis=0)
    x=np.linspace(0,d[-1],n,endpoint=not closed)
    return np.column_stack([np.interp(x,d,p[:,i]) for i in range(2)])

def interpolate(a,b,t,tag):
    if tag=='box': return a+(b-a)*t
    if tag=='polyline':
        a,b=resample(a,64),resample(b,64)
        if np.sum((a-b[::-1])**2)<np.sum((a-b)**2): b=b[::-1]
    else:
        a,b=resample(a,64,True),resample(b,64,True)
        b=min((np.roll(q,k,axis=0) for q in (b,b[::-1]) for k in range(64)),key=lambda q:np.sum((a-q)**2))
    return a+(b-a)*t

def geometry(p,tag,buffer):
    if not np.isfinite(p).all(): raise ValueError('Nonfinite coordinates')
    if tag=='box':
        if not np.all(p[1]>p[0]): raise ValueError('Invalid box')
        return box(*p.flatten())
    if tag=='polyline': return LineString(p).buffer(buffer)
    return make_valid(Polygon(p))

def load(path,n,buffer):
    root=ET.parse(path).getroot(); task=root.find('meta/task')
    if task is None: task=root.find('meta/job')
    if root.tag!='annotations' or task is None: raise ValueError(f'{path}: expected CVAT XML with meta/task or meta/job')
    if int(task.findtext('size','-1'))!=n: raise ValueError(f'{path}: size must be {n}')
    if int(task.findtext('start_frame','0'))!=0 or int(task.findtext('stop_frame',str(n-1)))!=n-1: raise ValueError(f'{path}: expected frames 0..{n-1}')
    if task.findtext('frame_filter','').strip(): raise ValueError(f'{path}: frame filter unsupported')
    size=(int(task.findtext('original_size/width','0')),int(task.findtext('original_size/height','0')))
    out=[[] for _ in range(n)]; seen=set(); warnings=[]
    images=root.findall('image')
    if images:
        ids=set()
        sizes=set()
        for im in images:
            f=int(im.get('id')); sizes.add((int(im.get('width')),int(im.get('height'))))
            if f in ids or not 0<=f<n: raise ValueError(f'{path}: invalid image ID')
            ids.add(f)
            for i,e in enumerate(im):
                label=e.get('label')
                if e.get('outside','0')=='1': continue
                if label not in CLASSES: continue
                if e.tag!=CLASSES[label]: raise ValueError(f'{path}: wrong geometry for {label}')
                q=coords(e); g=geometry(q,e.tag,buffer)
                if g.is_empty or g.area<=0: raise ValueError(f'{path}: degenerate shape frame {f}')
                out[f].append(dict(id=f'shape_{f}_{i}',label=label,p=q,g=g,attrs={v.get('name'):v.text or '' for v in e.findall('attribute')}))
        if ids!=set(range(n)) or len(sizes)!=1: raise ValueError(f'{path}: incomplete images or inconsistent sizes')
        size=sizes.pop()
        warnings.append('image_shapes_without_track_ids')
    if min(size)<=0:
        size=None
        warnings.append('missing_original_size_not_verified')
    for track in root.findall('track'):
        label=track.get('label'); tid=track.get('id')
        if label not in CLASSES: continue
        if tid is None or tid in seen: raise ValueError(f'{path}: invalid track ID')
        seen.add(tid); tag=CLASSES[label]
        if any(e.tag in ('box','polygon','polyline','mask','points','ellipse') and e.tag!=tag for e in track): raise ValueError(f'{path}: wrong geometry for {label}')
        es=sorted(track.findall(tag),key=lambda e:int(e.get('frame')))
        if not es: raise ValueError(f'{path}: empty track {tid}')
        fs=[int(e.get('frame')) for e in es]
        if len(set(fs))!=len(fs) or min(fs)<0 or max(fs)>=n: raise ValueError(f'{path}: invalid frame sequence')
        attrs={e.get('name'):e.text or '' for e in track.findall('attribute')}
        for i,e in enumerate(es):
            attrs.update({v.get('name'):v.text or '' for v in e.findall('attribute')})
            if e.get('outside','0')=='1': continue
            start=fs[i]; end=fs[i+1] if i+1<len(es) else n
            p=coords(e)
            for f in range(start,end):
                q=p
                if f>start and i+1<len(es):
                    q=interpolate(p,coords(es[i+1]),(f-start)/(end-start),tag)
                    if tag!='box' and 'approx_polygon_interpolation' not in warnings: warnings.append('approx_polygon_interpolation')
                g=geometry(q,tag,buffer)
                if g.is_empty or g.area<=0: raise ValueError(f'{path}: degenerate geometry track {tid}, frame {f}')
                out[f].append(dict(id=tid,label=label,p=q,g=g,attrs=attrs.copy()))
    return out,size,warnings

def iou(a,b):
    x=a.intersection(b).area; u=a.area+b.area-x
    return x/u if u else 0

def deviation(a,b):
    a,b=resample(a,100),resample(b,100)
    d=np.linalg.norm(a[:,None,:]-b[None,:,:],axis=2)
    return float((d.min(axis=0).mean()+d.min(axis=1).mean())/2)

def match(a,b,threshold):
    s=np.array([[iou(x['g'],y['g']) for y in b] for x in a])
    if not a or not b: return []
    # Maximize number of eligible matches before total IoU.
    reward=np.where(s>=threshold, min(len(a),len(b))+1+s,0)
    r,c=linear_sum_assignment(-reward)
    return [(i,j,float(s[i,j])) for i,j in zip(r,c) if s[i,j]>=threshold]

def kappa(pairs):
    n=len(pairs)
    if not n: return None
    a,b=zip(*pairs); ca,cb=Counter(a),Counter(b)
    po=sum(x==y for x,y in pairs)/n; pe=sum(ca[k]*cb[k] for k in ca)/n**2
    return (po-pe)/(1-pe) if pe<1-1e-12 else None

def write_csv(path,rows,fields):
    with path.open('w',encoding='utf-8-sig',newline='') as f:
        w=csv.DictWriter(f,fieldnames=fields); w.writeheader(); w.writerows(rows)

def main():
    print('IAA tool v2.1 - supports task/job and image/track XML')
    p=argparse.ArgumentParser(); p.add_argument('--input',type=Path,required=True); p.add_argument('--out',type=Path,required=True); p.add_argument('--version',choices=['v0','v1'],default='v0'); p.add_argument('--team',default='188'); p.add_argument('--clips',nargs='+',default=['c08','c10']); p.add_argument('--frames',type=int,default=20); p.add_argument('--iou',type=float,default=.5); p.add_argument('--lane-buffer',type=float,default=5); args=p.parse_args()
    if not 0<args.iou<=1 or args.lane_buffer<=0 or args.frames<=0: p.error('Invalid metric configuration')
    files=defaultdict(dict); pattern=re.compile(rf'{re.escape(args.team)}_(c\d+)_(.+)_{args.version}\.xml$',re.I)
    for path in sorted(args.input.rglob('*.xml')):
        m=pattern.fullmatch(path.name)
        if not m: continue
        clip,name=m.groups(); name=name.lower()
        if clip not in args.clips or name.replace('-','_') in ('team_gold','gold'): continue
        if name in files[clip]: raise ValueError(f'Duplicate file: {clip}/{name}')
        files[clip][name]=path
    names=set(files[args.clips[0]])
    if len(names)!=3 or any(set(files[c])!=names for c in args.clips): raise ValueError('Expected the same 3 annotators for every overlap clip')
    metrics=[]; kappas=[]; events=[]; temporal=[]; manifest=[]; totals=defaultdict(lambda:[0,0,0]); all_attrs=defaultdict(list)
    def event(clip,a,b,f,label,kind,ida='',idb='',detail=''):
        events.append(dict(clip=clip,a=a,b=b,frame=f,label=label,event=kind,id_a=ida,id_b=idb,detail=detail))
    for clip in args.clips:
        loaded={}; trackable={}
        for name,path in files[clip].items():
            frames,size,warnings=load(path,args.frames,args.lane_buffer); loaded[name]=(frames,size); trackable[name]='image_shapes_without_track_ids' not in warnings
            manifest.append(dict(clip=clip,annotator=name,file=str(path),sha256=hashlib.sha256(path.read_bytes()).hexdigest(),warnings=warnings))
            prev={}
            if not trackable[name]: continue
            for f,objects in enumerate(frames):
                cur={(o['label'],o['id']):o for o in objects}
                for key,o in cur.items():
                    if key not in prev: continue
                    for attr in ATTR[key[0]]:
                        x=prev[key]['attrs'].get(attr); y=o['attrs'].get(attr)
                        if x not in (None,'') and y not in (None,'') and x!=y:
                            event(clip,name,'',f,key[0],'flicker_candidate',key[1],detail=f'{attr}: {x} -> {y}; verify actual scene')
                prev=cur
        if len({s for _,s in loaded.values() if s is not None})>1: raise ValueError(f'{clip}: image size mismatch')
        for a,b in itertools.combinations(sorted(names),2):
            fa,fb=loaded[a][0],loaded[b][0]
            for label in CLASSES:
                na=nb=tp=0; overlaps=[]; deviations=[]; pairs=defaultdict(list); prev_a={}; prev_b={}; sw_a=sw_b=0
                for f in range(args.frames):
                    aa=[o for o in fa[f] if o['label']==label]; bb=[o for o in fb[f] if o['label']==label]; na+=len(aa); nb+=len(bb)
                    matches=match(aa,bb,args.iou); tp+=len(matches); cur_a={}; cur_b={}
                    for i,j,s in matches:
                        x,y=aa[i],bb[j]; u,v=x['id'],y['id']; overlaps.append(s); cur_a[u]=v; cur_b[v]=u
                        if trackable[a] and trackable[b] and u in prev_a and prev_a[u]!=v:
                            sw_b+=1; event(clip,a,b,f,label,'id_switch_candidate_b',u,v,f'previous B ID {prev_a[u]}')
                        if trackable[a] and trackable[b] and v in prev_b and prev_b[v]!=u:
                            sw_a+=1; event(clip,a,b,f,label,'id_switch_candidate_a',u,v,f'previous A ID {prev_b[v]}')
                        if label=='lane':
                            d=deviation(x['p'],y['p']); deviations.append(d)
                            if d>5: event(clip,a,b,f,label,'lane_deviation',u,v,f'{d:.3f} px')
                        for attr in ATTR[label]:
                            av=x['attrs'].get(attr); bv=y['attrs'].get(attr)
                            if av in (None,'') or bv in (None,''):
                                event(clip,a,b,f,label,'missing_attribute',u,v,attr); continue
                            pairs[attr].append((av,bv)); all_attrs[label,attr].append((av,bv))
                            if av!=bv: event(clip,a,b,f,label,'attribute_disagreement',u,v,f'{attr}: {av} vs {bv}')
                    for i,x in enumerate(aa):
                        if i not in {m[0] for m in matches}: event(clip,a,b,f,label,'unmatched_a',x['id'])
                    for j,y in enumerate(bb):
                        if j not in {m[1] for m in matches}: event(clip,a,b,f,label,'unmatched_b','',y['id'])
                    prev_a,prev_b=cur_a,cur_b
                row=dict(clip=clip,a=a,b=b,label=label,n_a=na,n_b=nb,matches=tp,precision=tp/na if na else None,recall=tp/nb if nb else None,f1=2*tp/(na+nb) if na+nb else None,mean_iou=float(np.mean(overlaps)) if overlaps else None,lane_deviation_px=float(np.mean(deviations)) if deviations else None,id_switch_candidate_a=sw_a if trackable[a] and trackable[b] and tp else None,id_switch_candidate_b=sw_b if trackable[a] and trackable[b] and tp else None)
                metrics.append(row); totals[label][0]+=na; totals[label][1]+=nb; totals[label][2]+=tp
                for attr in ATTR[label]:
                    ps=pairs[attr]; kappas.append(dict(clip=clip,a=a,b=b,label=label,attribute=attr,n=len(ps),agreement=sum(x==y for x,y in ps)/len(ps) if ps else None,kappa=kappa(ps)))
    args.out.mkdir(parents=True,exist_ok=True)
    write_csv(args.out/'pairwise_metrics.csv',metrics,list(metrics[0])); write_csv(args.out/'attribute_kappa.csv',kappas,list(kappas[0])); write_csv(args.out/'disagreements.csv',events,['clip','a','b','frame','label','event','id_a','id_b','detail'])
    aggregate=[dict(label=l,n_a=a,n_b=b,matches=t,f1=2*t/(a+b) if a+b else None) for l,(a,b,t) in totals.items()]
    write_csv(args.out/'class_summary.csv',aggregate,list(aggregate[0]))
    low=sorted((r for r in metrics if r['f1'] is not None),key=lambda r:r['f1'])[:3]
    fmt=lambda x:'N/A' if x is None else f'{x:.4f}'
    lines=[f'# IAA {args.version} - Team {args.team}', '', f'Frames per clip: {args.frames}; IoU >= {args.iou}; lane buffer radius {args.lane_buffer} px.', 'Pairwise agreement, not accuracy against ground truth. A is precision denominator, B recall denominator.', '', '| Class | A count | B count | Matches | Micro F1 |','|---|---:|---:|---:|---:|']
    lines += [f"| {r['label']} | {r['n_a']} | {r['n_b']} | {r['matches']} | {fmt(r['f1'])} |" for r in aggregate]
    lines += ['', '## Pairwise results','| Clip | A | B | Class | Precision | Recall | F1 | Mean IoU | Lane px | ID switch candidates A/B |','|---|---|---|---|---:|---:|---:|---:|---:|---|']
    lines += [f"| {r['clip']} | {r['a']} | {r['b']} | {r['label']} | {fmt(r['precision'])} | {fmt(r['recall'])} | {fmt(r['f1'])} | {fmt(r['mean_iou'])} | {fmt(r['lane_deviation_px'])} | {fmt(r['id_switch_candidate_a'])}/{fmt(r['id_switch_candidate_b'])} |" for r in metrics]
    lines += ['', '## Attribute agreement (per pair, per clip)', '| Clip | A | B | Class | Attribute | N | Agreement | Kappa |','|---|---|---|---|---|---:|---:|---:|']
    lines += [f"| {r['clip']} | {r['a']} | {r['b']} | {r['label']} | {r['attribute']} | {r['n']} | {fmt(r['agreement'])} | {fmt(r['kappa'])} |" for r in kappas]
    lines += ['', '## Three lowest F1 groups (review actual frames in disagreements.csv)']+[f"- {r['clip']} / {r['a']} vs {r['b']} / {r['label']}: {fmt(r['f1'])}" for r in low]
    lines += ['', '## Temporal review', f"- ID switch candidates: {sum((r['id_switch_candidate_a'] or 0)+(r['id_switch_candidate_b'] or 0) for r in metrics)} (pairwise events, not unique physical objects).", f"- Flicker candidates: {sum(e['event']=='flicker_candidate' for e in events)} (confirm against images; confirmed count not measured).", '- Image shapes have no persistent track IDs: temporal metrics unavailable for those annotators and pairwise ID switches involving them. Missing track XML dimensions cannot be verified.', '- Different numeric IDs across annotators are not errors. Only changes of matched IDs in consecutive frames are flagged.', '- Polygon/polyline interpolation is an approximation if keyframes are sparse. Prefer CVAT export containing all visible frames.', '- N/A: no denominator or kappa undefined for constant categories. Missing attributes excluded, listed separately.', '- Scene type and confirmed edge cases must be filled by team. Shared prelabels may inflate agreement.']
    (args.out/'iaa_report.md').write_text('\n'.join(lines)+'\n',encoding='utf-8')
    (args.out/'manifest.json').write_text(json.dumps(dict(config=vars(args),files=manifest),default=str,indent=2),encoding='utf-8')
    print('\n'.join(lines[:12])); print('Output:',args.out)

if __name__=='__main__': main()
