import os,uuid,io,json
from pathlib import Path
from datetime import datetime,timezone
from fastapi import FastAPI,HTTPException,UploadFile,File,Query
from fastapi.middleware.cors import CORSMiddleware
from pymongo import MongoClient
from pydantic import BaseModel,Field
from pypdf import PdfReader
import pandas as pd
import joblib
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.metrics.pairwise import cosine_similarity
from ml.train import FEATURES,CODES,OUT
app=FastAPI(title='HealthVerse AI — synthetic research demo')
app.add_middleware(CORSMiddleware,allow_origins=['http://localhost:5173'],allow_methods=['*'],allow_headers=['*'])
db=MongoClient(os.getenv('MONGO_URI','mongodb://localhost:27017'))[os.getenv('MONGO_DB','health_verse')]
def clean(cursor): return list(cursor)
def patient(pid):
 p=db.patients.find_one({'Id':pid},{'_id':0});
 if not p: raise HTTPException(404,'Synthetic patient not found')
 return p
@app.get('/api/health')
def health(): db.command('ping'); return {'status':'ok','mode':'synthetic local demo'}
@app.get('/api/patients')
def patients(): return clean(db.patients.find({}, {'_id':0,'Id':1,'GENDER':1,'BIRTHDATE':1}).limit(100))
@app.get('/api/passport/{pid}')
def passport(pid:str):
 patient(pid); return {c:clean(db[c].find({'PATIENT':pid},{'_id':0}).sort('DATE' if c=='observations' else 'START',-1).limit(100)) for c in ['observations','conditions','encounters','medications']}
@app.get('/api/twin/{pid}')
def twin(pid:str):
 p=patient(pid); state={}; latest=db.encounters.find_one({'PATIENT':pid},sort=[('START',-1)]); t=pd.Timestamp(latest['START']) if latest else pd.Timestamp.now(tz='UTC'); state['age']=(t-pd.Timestamp(p['BIRTHDATE'])).days/365.25
 for code,name in CODES.items():
  r=db.observations.find_one({'PATIENT':pid,'CODE':code,'DATE':{'$gte':str(t-pd.Timedelta(days=730)),'$lte':str(t)}},sort=[('DATE',-1)]); state[name]=float(r['VALUE']) if r else None
 state['encounters']=db.encounters.count_documents({'PATIENT':pid,'START':{'$lte':str(t)}}); state['medications']=db.medications.count_documents({'PATIENT':pid,'START':{'$lte':str(t)}})
 result={'patient':pid,'as_of':str(t),'state':state,'risks':{},'notice':'Synthetic research only; not clinical advice'}
 for name,code in [('diabetes','44054006'),('hypertension','59621000')]:
  path=OUT/f'{name}.joblib'; reason=None
  if db.conditions.find_one({'PATIENT':pid,'CODE':code}): reason='Recorded condition; incident-risk model not applicable'
  elif not path.exists(): reason='Model not trained'
  elif state['age']<18 or sum(v is None for v in state.values())>3: reason='Insufficient applicable data'
  if reason: result['risks'][name]={'status':reason}; continue
  model=joblib.load(path); X=pd.DataFrame([state],columns=FEATURES).astype(float); result['risks'][name]={'probability':float(model.predict_proba(X)[0,1]),'status':'experimental synthetic estimate'}
 db.twin_states.insert_one({**result,'version':str(uuid.uuid4()),'created_at':datetime.now(timezone.utc)}); return result
@app.get('/api/facilities')
def facilities(lat:float=Query(ge=-90,le=90),lon:float=Query(ge=-180,le=180),category:str='hospital'):
 return clean(db.facilities.aggregate([{'$geoNear':{'near':{'type':'Point','coordinates':[lon,lat]},'distanceField':'distance_m','spherical':True,'maxDistance':100000,'query':{'properties.cleaned_category':category}}},{'$limit':30},{'$project':{'_id':0}}]))
@app.get('/api/schemes')
def schemes(): return clean(db.schemes.find({}, {'_id':0}))
@app.post('/api/documents/{pid}')
async def upload(pid:str,file:UploadFile=File(...)):
 patient(pid); raw=await file.read(10_000_001)
 if len(raw)>10_000_000: raise HTTPException(413,'PDF too large')
 try: pages=[p.extract_text() or '' for p in PdfReader(io.BytesIO(raw)).pages]
 except Exception: raise HTTPException(400,'Invalid PDF')
 if not any(p.strip() for p in pages): raise HTTPException(422,'No text; OCR required')
 ident=str(uuid.uuid4()); db.documents.insert_one({'id':ident,'patient':pid,'name':file.filename,'pages':pages}); return {'id':ident,'pages':len(pages)}
class Question(BaseModel): question:str=Field(min_length=1,max_length=500)
@app.post('/api/rag/{pid}')
def rag(pid:str,q:Question):
 patient(pid); chunks=[(d['name'],i+1,p) for d in db.documents.find({'patient':pid}) for i,p in enumerate(d['pages']) if p.strip()];
 if not chunks:return {'answer':'No uploaded text evidence','sources':[]}
 try:
  matrix=TfidfVectorizer().fit_transform([x[2] for x in chunks]+[q.question]); scores=cosine_similarity(matrix[-1],matrix[:-1])[0]
 except ValueError:return {'answer':'No searchable evidence','sources':[]}
 sources=[{'document':chunks[i][0],'page':chunks[i][1],'excerpt':chunks[i][2][:1800]} for i in scores.argsort()[-3:][::-1] if scores[i]>.05]; return {'answer':'Extractive evidence only; no generated medical interpretation' if sources else 'Insufficient evidence','sources':sources}
class QueueInput(BaseModel): stage:str='Triage'; patient_type:int=Field(ge=1,le=4); queue:int=Field(ge=0,le=100)
@app.post('/api/hospital/predict')
def predict(q:QueueInput):
 path=OUT/'hospital.joblib'
 if not path.exists(): raise HTTPException(503,'Train hospital model first')
 model,cols=joblib.load(path)
 if 'stage_'+q.stage not in cols: raise HTTPException(400,'Unknown stage')
 x=pd.DataFrame([{'type':q.patient_type,'queue':q.queue,'stage_'+q.stage:1}]).reindex(columns=cols,fill_value=0); return {'duration_minutes':float(model.predict(x)[0]),'target':'arrival-to-exit duration, not pure waiting time'}
class Sim(BaseModel): arrivals:int=Field(ge=1,le=60); doctors:int=Field(ge=1,le=10); service:int=Field(ge=1,le=60)
@app.post('/api/hospital/simulate')
def simulate(q:Sim):
 import simpy,random,statistics
 rng=random.Random(42); env=simpy.Environment(); resource=simpy.Resource(env,capacity=q.doctors); waits=[]
 def visit():
  start=env.now
  with resource.request() as req:
   yield req; waits.append(env.now-start); yield env.timeout(rng.expovariate(1/q.service))
 def arrivals():
  for _ in range(200):
   yield env.timeout(rng.expovariate(q.arrivals/60)); env.process(visit())
 env.process(arrivals()); env.run(); return {'mean_wait_minutes':statistics.mean(waits),'patients':len(waits),'assumption':'exponential arrivals and service, FIFO synthetic simulation'}
@app.get('/api/metrics')
def metrics(): return {p.stem:json.loads(p.read_text()) for p in OUT.glob('*metrics.json')}
