"""Normalize a source CSV into a six-label text,label training CSV.
Input columns: text and label OR labels. Multi-label rows mapping to conflicting
project classes are dropped rather than assigned an arbitrary dominant label.
"""
import argparse, re
import pandas as pd
from ai_engine.inference.predictor import EMOTIONS

MAP={
 'joy':'Joy','happiness':'Joy','happy':'Joy','love':'Joy','amusement':'Joy','excitement':'Joy','optimism':'Joy','gratitude':'Joy','pride':'Joy','relief':'Joy','admiration':'Joy','approval':'Joy','acceptance':'Joy','anticipation':'Joy',
 'sadness':'Sadness','grief':'Sadness','disappointment':'Sadness','remorse':'Sadness',
 'anger':'Anger','annoyance':'Anger','disapproval':'Anger',
 'fear':'Fear','nervousness':'Fear',
 'surprise':'Surprise','realization':'Surprise',
 'neutral':'Neutral'
}
def map_labels(value):
    if pd.isna(value): return None
    labels=[x.strip().lower() for x in re.split(r'[,;|/]+',str(value)) if x.strip()]
    mapped={MAP[x] for x in labels if x in MAP}
    return next(iter(mapped)) if len(mapped)==1 else None

def prepare(source,destination):
    df=pd.read_csv(source)
    cols={c.lower().strip():c for c in df.columns}
    if 'text' not in cols or not ({'label','labels'} & set(cols)): raise ValueError('Input CSV must contain text and label or labels columns.')
    label_col=cols.get('label') or cols.get('labels')
    out=pd.DataFrame({'text':df[cols['text']].astype(str).str.strip(),'label':df[label_col].map(map_labels)})
    for optional in ('language','source','source_split','split'):
        if optional in cols: out[optional]=df[cols[optional]].astype(str)
    out=out.dropna(subset=['label']);out=out[out.text.ne('')]
    consistent=out.groupby('text')['label'].nunique()
    out=out[out['text'].map(consistent)==1].drop_duplicates(subset=['text'])
    missing=set(EMOTIONS)-set(out.label.unique())
    out.to_csv(destination,index=False,encoding='utf-8-sig')
    return {'source_rows':len(df),'prepared_rows':len(out),'dropped_rows':len(df)-len(out),'class_counts':out.label.value_counts().to_dict(),'missing_classes':sorted(missing)}
if __name__=='__main__':
 p=argparse.ArgumentParser();p.add_argument('--input',required=True);p.add_argument('--output',required=True);a=p.parse_args();print(prepare(a.input,a.output))
