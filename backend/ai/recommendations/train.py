"""Train the clothing verdict model. CSV columns: undertone,skin_depth,body_shape,size,garment_size,silhouette,colour_hex,verdict
where verdict is a HUMAN rating ('Suits you' | 'Could work' | 'May not suit you').
Run from backend/:  pip install scikit-learn joblib && python -m ai.recommendations.train ratings.csv fit.joblib"""
import csv, sys, joblib
from sklearn.ensemble import RandomForestClassifier
from sklearn.metrics import classification_report
from sklearn.model_selection import train_test_split
from .suitability import features

rows = list(csv.DictReader(open(sys.argv[1])))
X = [features(r, r["colour_hex"]) for r in rows]
y = [r["verdict"] for r in rows]
Xtr, Xte, ytr, yte = train_test_split(X, y, test_size=.2, stratify=y, random_state=42)
model = RandomForestClassifier(n_estimators=200, min_samples_leaf=5, random_state=42).fit(Xtr, ytr)
print(classification_report(yte, model.predict(Xte)))
joblib.dump(model, sys.argv[2])
