# 一次性：重抓「有更正」的官方答案檔，把文字存下來核對
import json,gzip,subprocess,sys,tempfile,threading,time,urllib.request,os
from concurrent.futures import ThreadPoolExecutor
L=json.load(open('probe/list.json')); out={}; bad={}
def one(x):
    pid,u=x; why=''
    for i in range(3):
        try:
            d=urllib.request.urlopen(urllib.request.Request(u,headers={'User-Agent':'Mozilla/5.0 (study-system; exam archive)'}),timeout=60).read()
            if d[:4]!=b'%PDF': raise ValueError('不是 PDF %d'%len(d))
            with tempfile.NamedTemporaryFile(suffix='.pdf') as f:
                f.write(d); f.flush()
                out[pid]=subprocess.run(['pdftotext','-layout',f.name,'-'],capture_output=True,text=True).stdout
            time.sleep(1); break
        except Exception as e: why=str(e)[:80]; time.sleep(3*(i+1))
    else: bad[pid]=why
    n=len(out)+len(bad)
    if n%200==0: print(n,len(bad),flush=True)
with ThreadPoolExecutor(2) as ex: list(ex.map(one,L))
json.dump({'text':out,'bad':bad},gzip.open('probe/text.json.gz','wt'),ensure_ascii=False)
print('完成',len(out),'失敗',len(bad))
