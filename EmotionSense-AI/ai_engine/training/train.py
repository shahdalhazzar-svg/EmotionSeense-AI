"""Fine-tune XLM-RoBERTa for six-class single-label emotion recognition."""
import argparse, json, random, inspect
from pathlib import Path
import numpy as np
import pandas as pd
import torch
from sklearn.model_selection import train_test_split
from datasets import Dataset
from transformers import AutoTokenizer, AutoModelForSequenceClassification, TrainingArguments, Trainer, DataCollatorWithPadding
from ai_engine.inference.predictor import EMOTIONS
from ai_engine.preprocessing.text import preprocess_text
from ai_engine.evaluation.metrics import evaluate_predictions

BASE_CHECKPOINT='FacebookAI/xlm-roberta-base'

def main():
    p=argparse.ArgumentParser();p.add_argument('--data',required=True);p.add_argument('--output',default='ai_engine/models/active');p.add_argument('--epochs',type=int,default=3);p.add_argument('--batch-size',type=int,default=4);p.add_argument('--learning-rate',type=float,default=2e-5);p.add_argument('--max-length',type=int,default=192);p.add_argument('--seed',type=int,default=42);p.add_argument('--checkpoint',default=BASE_CHECKPOINT);a=p.parse_args()
    random.seed(a.seed);np.random.seed(a.seed);torch.manual_seed(a.seed)
    df=pd.read_csv(a.data).dropna(subset=['text','label']).copy();df['text']=df.text.astype(str).map(preprocess_text);df['label']=df.label.astype(str).str.strip().str.title();df=df[(df.text!='')&df.label.isin(EMOTIONS)].copy()
    consistent=df.groupby('text')['label'].nunique()
    df=df[df['text'].map(consistent)==1].drop_duplicates(subset=['text']).reset_index(drop=True)
    counts=df.label.value_counts();missing=set(EMOTIONS)-set(counts.index)
    if missing:raise SystemExit('Dataset missing required classes: '+', '.join(sorted(missing)))
    if counts.min()<10:raise SystemExit('Each class needs at least 10 unique training examples. Counts: '+str(counts.to_dict()))
    label2id={label:i for i,label in enumerate(EMOTIONS)};df['labels']=df.label.map(label2id)
    if 'split' in df.columns and {'train','validation','test'}.issubset(set(df['split'].astype(str).str.lower())):
        split_values=df['split'].astype(str).str.lower()
        train=df[split_values.eq('train')].copy();val=df[split_values.eq('validation')].copy();test=df[split_values.eq('test')].copy()
        if min(len(train),len(val),len(test))==0:raise SystemExit('Source-preserved train/validation/test splits must all contain rows.')
        train_counts=train.label.value_counts()
        missing_train=set(EMOTIONS)-set(train.label.unique())
        if missing_train:raise SystemExit('Training split missing required classes: '+', '.join(sorted(missing_train)))
        if train_counts.min()<10:raise SystemExit('Each class needs at least 10 unique examples in the training split. Counts: '+str(train_counts.to_dict()))
    else:
        train,temp=train_test_split(df,test_size=.2,random_state=a.seed,stratify=df.labels)
        val,test=train_test_split(temp,test_size=.5,random_state=a.seed,stratify=temp.labels)
    tokenizer=AutoTokenizer.from_pretrained(a.checkpoint)
    def encode(frame):
        ds=Dataset.from_pandas(frame[['text','labels']].reset_index(drop=True),preserve_index=False)
        return ds.map(lambda batch:tokenizer(batch['text'],truncation=True,max_length=a.max_length),batched=True,remove_columns=['text'])
    model=AutoModelForSequenceClassification.from_pretrained(a.checkpoint,num_labels=6,id2label={i:e for i,e in enumerate(EMOTIONS)},label2id=label2id)
    model.config.problem_type='single_label_classification'
    use_cuda=torch.cuda.is_available()
    kwargs=dict(output_dir='training_output',num_train_epochs=a.epochs,learning_rate=a.learning_rate,per_device_train_batch_size=a.batch_size,per_device_eval_batch_size=a.batch_size,eval_strategy='epoch',save_strategy='epoch',load_best_model_at_end=True,metric_for_best_model='eval_loss',report_to='none',seed=a.seed,fp16=use_cuda,gradient_checkpointing=True,save_total_limit=2,logging_steps=25,weight_decay=0.01,warmup_ratio=0.1)
    if 'eval_strategy' not in inspect.signature(TrainingArguments.__init__).parameters:
        kwargs['evaluation_strategy']=kwargs.pop('eval_strategy')
    args=TrainingArguments(**kwargs)
    class WeightedTrainer(Trainer):
        def compute_loss(self, model, inputs, return_outputs=False, **kwargs):
            labels=inputs.pop('labels')
            outputs=model(**inputs)
            weights=torch.tensor([len(train)/(len(EMOTIONS)*max(1,int((train.label==emotion).sum()))) for emotion in EMOTIONS],dtype=torch.float32,device=outputs.logits.device)
            loss=torch.nn.functional.cross_entropy(outputs.logits,labels,weight=weights)
            return (loss,outputs) if return_outputs else loss
    trainer_kwargs=dict(model=model,args=args,train_dataset=encode(train),eval_dataset=encode(val),data_collator=DataCollatorWithPadding(tokenizer))
    if 'processing_class' in inspect.signature(Trainer.__init__).parameters: trainer_kwargs['processing_class']=tokenizer
    else: trainer_kwargs['tokenizer']=tokenizer
    trainer=WeightedTrainer(**trainer_kwargs)
    trainer.train();pred=trainer.predict(encode(test));metrics=evaluate_predictions(test.labels.tolist(),np.argmax(pred.predictions,axis=1).tolist())
    out=Path(a.output);out.mkdir(parents=True,exist_ok=True);trainer.save_model(out);tokenizer.save_pretrained(out)
    metrics_by_language={}
    if 'language' in test.columns:
        for language in test['language'].dropna().unique():
            mask=test['language'].eq(language).to_numpy()
            y_true=[label2id[x] for x in test.loc[mask,'label']]
            y_pred=np.argmax(pred.predictions[mask],axis=1).tolist()
            if y_true: metrics_by_language[str(language)]=evaluate_predictions(y_true,y_pred)
    metadata={'base_checkpoint':a.checkpoint,'labels':EMOTIONS,'seed':a.seed,'epochs':a.epochs,'batch_size':a.batch_size,'learning_rate':a.learning_rate,'max_length':a.max_length,'train_rows':len(train),'validation_rows':len(val),'test_rows':len(test),'train_label_counts':train.label.value_counts().to_dict(),'test_label_counts':test.label.value_counts().to_dict(),'class_weights':{e:round(len(train)/(len(EMOTIONS)*int((train.label==e).sum())),4) for e in EMOTIONS},'metrics':metrics,'metrics_by_language':metrics_by_language}
    (out/'metrics.json').write_text(json.dumps(metadata,ensure_ascii=False,indent=2),encoding='utf-8');(out/'label_order.json').write_text(json.dumps(EMOTIONS),encoding='utf-8')
    print(json.dumps(metadata,ensure_ascii=False,indent=2))
if __name__=='__main__':main()
