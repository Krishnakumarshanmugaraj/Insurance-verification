import numpy as np
from sklearn.linear_model import LogisticRegression
from sklearn.preprocessing import StandardScaler
import pickle
import os

MODEL_PATH = 'fraud_model.pkl'
SCALER_PATH = 'scaler.pkl'


def generate_training_data():
    """Generate synthetic training data for the model"""
    np.random.seed(42)
    n_samples = 1000

    # Features: fraud_score, otp_verified, doctor_verified, hospital_verified,
    #           relative_verified, claim_amount_normalized, claim_type_encoded

    X = []
    y = []

    for i in range(n_samples):
        otp_v = np.random.choice([0, 1], p=[0.1, 0.9])
        doc_v = np.random.choice([0, 1], p=[0.15, 0.85])
        hosp_v = np.random.choice([0, 1], p=[0.1, 0.9])
        rel_v = np.random.choice([0, 1], p=[0.2, 0.8])
        claim_amt = np.random.uniform(1000, 500000)
        claim_amt_norm = claim_amt / 500000
        claim_type = np.random.choice([0, 1, 2, 3])  # 0=General, 1=Surgery, 2=Death, 3=Maternity

        # Calculate base fraud score
        fraud_score = 0.0
        if not otp_v:
            fraud_score += 30
        if not doc_v:
            fraud_score += 25
        if not hosp_v:
            fraud_score += 20
        if not rel_v and claim_type in [1, 2]:
            fraud_score += 15
        if claim_amt > 300000:
            fraud_score += 10
        fraud_score = min(fraud_score + np.random.uniform(-5, 5), 100)
        fraud_score = max(fraud_score, 0)

        is_fraud = 1 if fraud_score >= 40 else 0
        # Add some noise
        if np.random.random() < 0.05:
            is_fraud = 1 - is_fraud

        X.append([
            fraud_score / 100,
            otp_v,
            doc_v,
            hosp_v,
            rel_v,
            claim_amt_norm,
            claim_type / 3
        ])
        y.append(is_fraud)

    return np.array(X), np.array(y)


def train_model():
    """Train and save the logistic regression model"""
    X, y = generate_training_data()

    scaler = StandardScaler()
    X_scaled = scaler.fit_transform(X)

    model = LogisticRegression(random_state=42, max_iter=1000)
    model.fit(X_scaled, y)

    with open(MODEL_PATH, 'wb') as f:
        pickle.dump(model, f)

    with open(SCALER_PATH, 'wb') as f:
        pickle.dump(scaler, f)

    print(f"Model trained! Accuracy on training data: {model.score(X_scaled, y):.4f}")
    return model, scaler


def load_model():
    """Load the trained model"""
    if not os.path.exists(MODEL_PATH) or not os.path.exists(SCALER_PATH):
        return train_model()

    with open(MODEL_PATH, 'rb') as f:
        model = pickle.load(f)

    with open(SCALER_PATH, 'rb') as f:
        scaler = pickle.load(f)

    return model, scaler


def predict_fraud(fraud_score, otp_verified, doctor_verified,
                  hospital_verified, relative_verified,
                  claim_amount, claim_type):
    """Predict fraud probability using ML model"""
    model, scaler = load_model()

    claim_type_map = {'General': 0, 'Surgery': 1, 'Death': 2, 'Maternity': 3,
                      'Accident': 0, 'Dental': 0, 'Optical': 0}
    claim_type_encoded = claim_type_map.get(claim_type, 0) / 3

    features = np.array([[
        fraud_score / 100,
        int(otp_verified),
        int(doctor_verified),
        int(hospital_verified),
        int(relative_verified),
        min(claim_amount / 500000, 1.0),
        claim_type_encoded
    ]])

    features_scaled = scaler.transform(features)
    prob = model.predict_proba(features_scaled)[0][1]
    return round(prob * 100, 2)


def calculate_fraud_score(otp_verified, doctor_verified, hospital_verified,
                          relative_verified, claim_amount, claim_type,
                          requires_relative=False):
    """Rule-based fraud score calculation"""
    score = 0

    if not otp_verified:
        score += 30
    if not doctor_verified:
        score += 25
    if not hospital_verified:
        score += 20
    if requires_relative and not relative_verified:
        score += 15
    if claim_amount > 300000:
        score += 5
    if claim_amount > 400000:
        score += 5

    return min(score, 100)


if __name__ == '__main__':
    train_model()
    print("Model training complete!")