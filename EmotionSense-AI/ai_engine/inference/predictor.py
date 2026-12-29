from pathlib import Path
from threading import Lock
from backend.app.core.config import settings
from ai_engine.preprocessing.text import preprocess_text, detect_language
EMOTIONS = ['Joy','Sadness','Anger','Fear','Surprise','Neutral']
class ModelUnavailable(RuntimeError): pass
class EmotionPredictor:
    """Lazy-loaded XLM-R classifier. It never fabricates fallback predictions."""
    def __init__(self): self._model=None; self._tokenizer=None; self._torch=None; self._device=None; self._lock=Lock(); self.version='unavailable'
    def load(self):
        if self._model is not None: return
        with self._lock:
            if self._model is not None: return
            try:
                import torch
                import json
                from transformers import AutoTokenizer, AutoModelForSequenceClassification
                path=Path(settings.model_path)
                if not (path/'config.json').exists():
                    raise FileNotFoundError(f'No fine-tuned local checkpoint found at {path}. Train the six-class model first.')
                source=str(path)
                tokenizer=AutoTokenizer.from_pretrained(source, local_files_only=True)
                model=AutoModelForSequenceClassification.from_pretrained(source, local_files_only=True)
                if int(model.config.num_labels) != 6:
                    raise ValueError(f'Checkpoint has {model.config.num_labels} labels; exactly six are required.')
                label_file=path/'label_order.json'
                if not label_file.is_file() or json.loads(label_file.read_text(encoding='utf-8')) != EMOTIONS:
                    raise ValueError('Checkpoint label_order.json must exactly match the six canonical project labels in order.')
                model.config.id2label={i:e for i,e in enumerate(EMOTIONS)}
                model.config.label2id={e:i for i,e in enumerate(EMOTIONS)}
                device='cuda' if settings.model_device=='auto' and torch.cuda.is_available() else ('cpu' if settings.model_device=='auto' else settings.model_device)
                model.to(device); model.eval()
                self._model,self._tokenizer,self._torch,self._device=model,tokenizer,torch,device
                self.version=source
            except Exception as exc: raise ModelUnavailable(f"XLM-R model is not ready. Install requirements and provide fine-tuned six-class weights. Details: {exc}") from exc
    def reset(self):
        with self._lock:
            self._model=None; self._tokenizer=None; self._torch=None; self._device=None; self.version='unavailable'
    def predict(self, text: str) -> dict:
        if not isinstance(text,str) or not text.strip(): raise ValueError('Text must not be empty')
        clean=preprocess_text(text)
        if not clean: raise ValueError('Text contains no analyzable content')
        self.load()
        encoded=self._tokenizer(clean,return_tensors='pt',truncation=True,max_length=settings.model_max_length)
        encoded={k:v.to(self._device) for k,v in encoded.items()}
        with self._torch.inference_mode(): probs=self._torch.softmax(self._model(**encoded).logits,dim=-1)[0].cpu().tolist()
        if len(probs)!=6: raise ModelUnavailable('Loaded checkpoint does not expose exactly six output classes.')
        idx=max(range(6),key=probs.__getitem__)
        return {'emotion':EMOTIONS[idx],'confidence':float(probs[idx]),'probabilities':{e:float(probs[i]) for i,e in enumerate(EMOTIONS)},'language':detect_language(text),'model_version':self.version}
predictor=EmotionPredictor()
