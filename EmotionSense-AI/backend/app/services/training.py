from __future__ import annotations
import json, subprocess, sys
from pathlib import Path
from datetime import datetime, timezone
from sqlalchemy.orm import Session
from backend.app.database.session import SessionLocal
from backend.app.models.entities import TrainingRecord, ModelVersion
from backend.app.core.config import ROOT

def execute_training(record_id: int, dataset_path: str, epochs: int, batch_size: int):
    db: Session = SessionLocal()
    log_path = ROOT / 'training_output' / f'training_{record_id}.log'
    output = ROOT / 'ai_engine' / 'models' / f'version_{record_id}'
    prepared = ROOT / 'datasets' / f'prepared_training_{record_id}.csv'
    try:
        record = db.get(TrainingRecord, record_id)
        if not record: return
        record.status='running'; record.started_at=datetime.now(timezone.utc); db.commit()
        log_path.parent.mkdir(parents=True,exist_ok=True)
        commands = [
            [sys.executable,'-m','ai_engine.preprocessing.prepare_dataset','--input',str((ROOT/dataset_path).resolve()),'--output',str(prepared)],
            [sys.executable,'-m','ai_engine.training.train','--data',str(prepared),'--epochs',str(epochs),'--batch-size',str(batch_size),'--output',str(output)]
        ]
        with log_path.open('w',encoding='utf-8') as log_file:
            for command in commands:
                result=subprocess.run(command,cwd=ROOT,stdout=log_file,stderr=subprocess.STDOUT,text=True)
                if result.returncode:
                    raise RuntimeError(f'Training command failed ({result.returncode}). See {log_path.relative_to(ROOT)}')
        metrics_file=output/'metrics.json'
        metadata=json.loads(metrics_file.read_text(encoding='utf-8'))
        version=ModelVersion(name=f'EmotionSense XLM-R fine-tune',version=f'1.0.{record_id}',checkpoint=output.relative_to(ROOT/'ai_engine'/'models').as_posix(),is_active=False,metrics=metadata)
        db.add(version);db.flush()
        record.model_version_id=version.id;record.status='completed';record.metrics=metadata;record.config={**(record.config or {}),'log_file':str(log_path.relative_to(ROOT)),'output':str(output.relative_to(ROOT)),'metadata':metadata};record.finished_at=datetime.now(timezone.utc);db.commit()
    except Exception as exc:
        db.rollback()
        record=db.get(TrainingRecord,record_id)
        if record:
            record.status='failed';record.metrics={'error':str(exc),'log_file':str(log_path.relative_to(ROOT))};record.config={**(record.config or {}),'error':str(exc)};record.finished_at=datetime.now(timezone.utc);db.commit()
    finally:
        db.close()
