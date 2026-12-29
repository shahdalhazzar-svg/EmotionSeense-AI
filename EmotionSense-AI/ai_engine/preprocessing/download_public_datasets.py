"""Download and map public emotion datasets into the project's six labels.

Sources:
- BRIGHTER (CC BY 4.0): English + Arabic dialect configs (eng, arq, ary).
- GoEmotions / Hugging Face mirror (Apache-2.0): English Reddit comments with 27 emotions + neutral.

Only rows with exactly one mapped target class are retained. Ambiguous multi-label
rows and disgust-only rows are excluded. BRIGHTER does not publish a neutral label;
Neutral examples therefore come from GoEmotions and are English-only in this corpus.
"""
from __future__ import annotations
import argparse, json
from pathlib import Path
import pandas as pd
from datasets import load_dataset
from ai_engine.inference.predictor import EMOTIONS
from ai_engine.preprocessing.text import preprocess_text

TARGET = {
    'joy':'Joy','happiness':'Joy','happy':'Joy','love':'Joy','amusement':'Joy','excitement':'Joy',
    'optimism':'Joy','gratitude':'Joy','pride':'Joy','relief':'Joy','admiration':'Joy','approval':'Joy',
    'acceptance':'Joy','anticipation':'Joy','sadness':'Sadness','grief':'Sadness','disappointment':'Sadness',
    'remorse':'Sadness','anger':'Anger','annoyance':'Anger','disapproval':'Anger','fear':'Fear',
    'nervousness':'Fear','surprise':'Surprise','realization':'Surprise','neutral':'Neutral'
}

def single_label(labels):
    mapped={TARGET[str(x).strip().lower()] for x in labels if str(x).strip().lower() in TARGET}
    return next(iter(mapped)) if len(mapped)==1 else None

def brighter_rows():
    out=[]
    for config, language in [('arq','ar'),('ary','ar'),('eng','en')]:
        ds=load_dataset('brighter-dataset/BRIGHTER-emotion-categories', config)
        for split in ds:
            for row in ds[split]:
                labels=[name for name in ('anger','fear','joy','sadness','surprise','disgust') if int(row.get(name,0) or 0)==1]
                label=single_label(labels)
                text=preprocess_text(str(row.get('text','')))
                if text and label:
                    out.append({'text':text,'label':label,'language':language,'source':'BRIGHTER','source_split':split,'split':'validation' if split=='dev' else split})
    return out

def goemotions_rows():
    out=[]
    ds=load_dataset('prova22303148/go_emotions', 'simplified')
    for split in ds:
        for row in ds[split]:
            labels=[]
            if isinstance(row.get('labels'),(list,tuple)):
                feature=ds[split].features.get('labels')
                for value in row['labels']:
                    labels.append(feature.feature.int2str(value) if hasattr(feature,'feature') else str(value))
            else:
                labels=[name for name in TARGET if name in row and int(row[name] or 0)==1]
                if 'neutral' in row and int(row.get('neutral') or 0)==1: labels.append('neutral')
            label=single_label(labels)
            text=preprocess_text(str(row.get('text','')))
            if text and label:
                out.append({'text':text,'label':label,'language':'en','source':'GoEmotions','source_split':split,'split':'validation' if split in ('dev','validation') else split})
    return out

def main():
    p=argparse.ArgumentParser();p.add_argument('--output',default='datasets/public_emotions.csv');p.add_argument('--limit-per-source',type=int,default=0,help='Optional reproducible cap per source/language for low-memory experiments. 0 keeps all.');p.add_argument('--seed',type=int,default=42);a=p.parse_args()
    rows=brighter_rows()+goemotions_rows()
    df=pd.DataFrame(rows)
    if not df.empty:
        consistent=df.groupby('text')['label'].nunique()
        split_counts=df.groupby('text')['split'].nunique()
        df=df[(df['text'].map(consistent)==1)&(df['text'].map(split_counts)==1)].drop_duplicates(subset=['text']).reset_index(drop=True)
    if a.limit_per_source:
        sampled=[]
        for _, group in df.groupby(['source','language','label','split']):
            sampled.append(group.sample(n=min(len(group),a.limit_per_source),random_state=a.seed))
        df=pd.concat(sampled,ignore_index=True) if sampled else df.iloc[0:0]
    missing=sorted(set(EMOTIONS)-set(df.label.unique()))
    if missing: raise SystemExit(f'Dataset does not contain all required labels: {missing}. No labels were fabricated.')
    Path(a.output).parent.mkdir(parents=True,exist_ok=True)
    df[['text','label','language','source','source_split','split']].to_csv(a.output,index=False,encoding='utf-8-sig')
    summary={'output':a.output,'rows':len(df),'sources':df.source.value_counts().to_dict(),'languages':df.language.value_counts().to_dict(),'labels':df.label.value_counts().to_dict(),'splits':df.split.value_counts().to_dict(),'missing_labels':missing,'note':'BRIGHTER has no explicit Neutral category; Neutral samples are English GoEmotions examples.'}
    Path(a.output).with_suffix('.metadata.json').write_text(json.dumps(summary,ensure_ascii=False,indent=2),encoding='utf-8')
    print(json.dumps(summary,ensure_ascii=False,indent=2))
if __name__=='__main__': main()
