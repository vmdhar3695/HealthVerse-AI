from pathlib import Path
import os,json,csv
from pymongo import MongoClient,GEOSPHERE
ROOT=Path(__file__).resolve().parents[1]/'source_data'
db=MongoClient(os.getenv('MONGO_URI','mongodb://localhost:27017'))[os.getenv('MONGO_DB','health_verse')]
def load(name,rows):
 c=db[name]; c.delete_many({}); batch=[]
 for row in rows:
  batch.append(row)
  if len(batch)==2000: c.insert_many(batch); batch=[]
 if batch:c.insert_many(batch)
 print(name,c.count_documents({}))
if __name__=='__main__':
 for f in (ROOT/'HealthTwin/Cleaned_Data').glob('*.csv'):
  with f.open(encoding='utf-8-sig') as h:
   rows=csv.DictReader(h); load(f.stem,({k:v for k,v in r.items() if k not in {'SSN','DRIVERS','PASSPORT','ADDRESS','FIRST','LAST','MAIDEN','LAT','LON'}} for r in rows)); db[f.stem].create_index('Id' if f.stem=='patients' else 'PATIENT')
 for f in (ROOT/'AIHospitalQueueOptimizer/Data_Cleaned').glob('*.csv'):
  with f.open(encoding='utf-8-sig') as h: load('hospital_'+f.stem,csv.DictReader(h))
 f=ROOT/'RuralHealthLocator/Data_Cleaned/india_healthcare_facilities_cleaned.geojson'; features=json.loads(f.read_text())['features']; load('facilities',({'source_id':r.get('id'),'location':r['geometry'],'properties':r['properties']} for r in features if r['geometry'] and r['geometry']['type']=='Point')); db.facilities.create_index([('location',GEOSPHERE)])
 with (ROOT/'RuralHealthLocator/Data_Raw/government_schemes/india_government_health_schemes.csv').open(encoding='utf-8-sig') as h: load('schemes',csv.DictReader(h))
