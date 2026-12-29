# 一次性：抓 48 份讀不出來的申論卷原檔，拿來修讀法
import json,os,time,urllib.request
os.makedirs('probe/pdf',exist_ok=True); bad={}
for pid,u,_ in json.load(open('probe/list2.json')):
    for i in range(3):
        try:
            d=urllib.request.urlopen(urllib.request.Request(u,headers={'User-Agent':'Mozilla/5.0 (study-system; exam archive)'}),timeout=60).read()
            if d[:4]!=b'%PDF': raise ValueError('不是 PDF %d'%len(d))
            open(f'probe/pdf/{pid}.pdf','wb').write(d); time.sleep(1); break
        except Exception as e: why=str(e)[:80]; time.sleep(3)
    else: bad[pid]=why
print('失敗',bad)
# 第二批：題目文字不見的 15 份
# 第三批 7 份
# 第四批 30 份
# 第五批 190 份
