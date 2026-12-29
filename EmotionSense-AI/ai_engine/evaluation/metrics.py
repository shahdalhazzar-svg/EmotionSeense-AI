from sklearn.metrics import accuracy_score, precision_recall_fscore_support, confusion_matrix
from ai_engine.inference.predictor import EMOTIONS
def evaluate_predictions(y_true, y_pred):
    labels=list(range(6))
    p,r,f,_=precision_recall_fscore_support(y_true,y_pred,labels=labels,zero_division=0)
    return {'accuracy':float(accuracy_score(y_true,y_pred)),'precision_macro':float(precision_recall_fscore_support(y_true,y_pred,average='macro',zero_division=0)[0]),'recall_macro':float(precision_recall_fscore_support(y_true,y_pred,average='macro',zero_division=0)[1]),'macro_f1':float(precision_recall_fscore_support(y_true,y_pred,average='macro',zero_division=0)[2]),'per_class_f1':{EMOTIONS[i]:float(f[i]) for i in labels},'confusion_matrix':confusion_matrix(y_true,y_pred,labels=labels).tolist(),'labels':EMOTIONS}
