import csv,statistics as st,collections as c,os,json
rows=list(csv.DictReader(open(os.path.expanduser('~/tpch-m2/results/hdfs/timings.csv'))))
def agg(tag):
    d=c.defaultdict(list)
    for r in rows:
        if r['tag']==tag and r['run']!='1': d[(int(float(r['sf'])),r['layout'],r['query'],r['cores'])].append(r)
    out={}
    for k,v in d.items():
        m=lambda f: st.median(float(x[f] or 0) for x in v)
        out[k]=dict(sec=m('seconds'),inGB=m('inputBytes')/2**30,shufMB=m('shuffleWriteBytes')/2**20,spillMB=m('diskBytesSpilled')/2**20,n=len(v),check=set(x['check'] for x in v))
    return out
if __name__=='__main__':
    for tag in ['scale','sweep8g']:
        print('==',tag)
        for k,v in sorted(agg(tag).items()): print(k,{a:(round(b,2) if isinstance(b,float) else b) for a,b in v.items()})
