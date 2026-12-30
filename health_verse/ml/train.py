from pathlib import Path
import pandas as pd
import numpy as np
import joblib, json
from sklearn.model_selection import train_test_split, GroupShuffleSplit
from sklearn.pipeline import make_pipeline
from sklearn.impute import SimpleImputer
from sklearn.linear_model import LogisticRegression
from sklearn.ensemble import RandomForestClassifier, RandomForestRegressor
from sklearn.calibration import CalibratedClassifierCV
from sklearn.metrics import roc_auc_score, average_precision_score, brier_score_loss, mean_absolute_error
from xgboost import XGBClassifier
ROOT=Path(__file__).resolve().parents[1]
DATA=ROOT/'source_data/HealthTwin/Cleaned_Data'; OUT=ROOT/'artifacts'; OUT.mkdir(exist_ok=True)
CODES={'8480-6':'sbp','8462-4':'dbp','8867-4':'pulse','39156-5':'bmi','4548-4':'hba1c','2339-0':'glucose'}
FEATURES=['age',*CODES.values(),'encounters','medications']
def cohort():
 p=pd.read_csv(DATA/'patients.csv'); o=pd.read_csv(DATA/'observations.csv',dtype={'CODE':str}); c=pd.read_csv(DATA/'conditions.csv',dtype={'CODE':str}); e=pd.read_csv(DATA/'encounters.csv'); m=pd.read_csv(DATA/'medications.csv')
 for df,col in [(o,'DATE'),(c,'START'),(e,'START'),(m,'START')]: df[col]=pd.to_datetime(df[col],utc=True,errors='coerce')
 rows=[]
 for _,r in p.iterrows():
  pid=r.Id; ev=e[e.PATIENT==pid]; ob=o[o.PATIENT==pid]; co=c[c.PATIENT==pid]; med=m[m.PATIENT==pid]
  if ev.empty: continue
  end=ev.START.max(); t=end-pd.Timedelta(days=365); age=(t-pd.to_datetime(r.BIRTHDATE,utc=True)).days/365.25
  if age<18 or ev.START.min()>t: continue
  row={'patient':pid,'age':age,'encounters':int((ev.START<=t).sum()),'medications':int((med.START<=t).sum())}
  for code,name in CODES.items():
   v=ob[(ob.CODE==code)&(ob.DATE<=t)&(ob.DATE>=t-pd.Timedelta(days=730))].sort_values('DATE'); row[name]=pd.to_numeric(v.VALUE,errors='coerce').iloc[-1] if len(v) else np.nan
  for name,code in [('diabetes','44054006'),('hypertension','59621000')]:
   dates=co[co.CODE==code].START; row[name]=np.nan if (dates<=t).any() else int(((dates>t)&(dates<=end)).any())
  rows.append(row)
 return pd.DataFrame(rows)
def train():
 d=cohort(); report={}
 for target in ['diabetes','hypertension']:
  a=d.dropna(subset=[target]); y=a[target].astype(int); X=a[FEATURES]; report[target]={'patients':len(a),'positives':int(y.sum())}
  if y.nunique()<2 or y.value_counts().min()<15: report[target]['status']='insufficient outcomes'; continue
  xtr,xt,ytr,yt=train_test_split(X,y,test_size=.25,stratify=y,random_state=42)
  models={'logistic':LogisticRegression(max_iter=1000),'forest':RandomForestClassifier(n_estimators=150,random_state=42),'xgboost':XGBClassifier(n_estimators=100,max_depth=3,random_state=42,n_jobs=2)}
  for name,model in models.items():
   pipe=make_pipeline(SimpleImputer(strategy='median',keep_empty_features=True),model); cal=CalibratedClassifierCV(pipe,cv=3); cal.fit(xtr,ytr); pred=cal.predict_proba(xt)[:,1]; report[target][name]={'auroc':roc_auc_score(yt,pred),'auprc':average_precision_score(yt,pred),'brier':brier_score_loss(yt,pred)}
   if name=='xgboost': joblib.dump(cal,OUT/f'{target}.joblib')
  report[target]['status']='synthetic retrospective research only'
 (OUT/'risk_metrics.json').write_text(json.dumps(report,indent=2)); print(report)
def hospital():
 rows=[]
 for f in (ROOT/'source_data/AIHospitalQueueOptimizer/Data_Cleaned').glob('*.csv'):
  d=pd.read_csv(f); arrival=next((c for c in d if 'Arrival Time' in c),None); exit=next((c for c in d if 'Exiting Time' in c),None)
  if not arrival or not exit: continue
  a=pd.to_datetime(d[arrival].str.strip(),errors='coerce',dayfirst=True); b=pd.to_datetime(d[exit].str.strip(),errors='coerce',dayfirst=True)
  for i,r in d.iterrows():
   duration=(b[i]-a[i]).total_seconds()/60
   if 0<=duration<=1440: rows.append({'patient':r['Patient ID'],'stage':f.stem,'type':r['Patient Type'],'queue':r['Queue Count Before Processing'],'duration':duration})
 d=pd.DataFrame(rows); X=pd.get_dummies(d[['stage','type','queue']],columns=['stage']); tr,te=next(GroupShuffleSplit(n_splits=1,test_size=.25,random_state=42).split(X,groups=d.patient)); model=RandomForestRegressor(n_estimators=100,random_state=42).fit(X.iloc[tr],d.duration.iloc[tr]); joblib.dump((model,list(X.columns)),OUT/'hospital.joblib'); (OUT/'hospital_metrics.json').write_text(json.dumps({'target':'arrival-to-exit duration, not pure wait','mae':mean_absolute_error(d.duration.iloc[te],model.predict(X.iloc[te])),'median_baseline_mae':mean_absolute_error(d.duration.iloc[te],np.repeat(d.duration.iloc[tr].median(),len(te)))},indent=2))
if __name__=='__main__': train(); hospital()
