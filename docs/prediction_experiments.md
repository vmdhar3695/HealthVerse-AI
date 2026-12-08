# HealthTwin AI – Preliminary Prediction Experiments

## 1. Objective

To investigate the feasibility of predicting future health measurements using historical patient data.

## 2. Models Evaluated

1. Linear Regression
2. Random Forest Regressor
3. Persistence Baseline

## 3. Feature Construction

The preliminary ML experiments use two previous target-parameter readings and elapsed-time information to predict the next reading.

## 4. Evaluation Metrics

- MAE – Mean Absolute Error
- RMSE – Root Mean Squared Error
- R2 – Coefficient of Determination

## 5. Preliminary R2 Results

| Parameter | Linear Regression | Random Forest |
|---|---:|---:|
| Glucose | 0.6781 | 0.7496 |
| HbA1c | 0.9730 | 0.9749 |
| Systolic BP | 0.3924 | 0.4281 |
| Diastolic BP | 0.4147 | 0.4885 |
| BMI | 0.9818 | 0.9825 |
| Heart Rate | -0.0020 | -0.1853 |
| Creatinine | 0.1159 | -0.0375 |
| Total Cholesterol | 0.0850 | 0.3168 |

## 6. Evaluation Findings

Random Forest obtained the highest R2 for six selected parameters.

Linear Regression obtained the highest R2 for Heart Rate and Creatinine.

Prediction performance varies across parameters.

## 7. Experimental Limitation

These are preliminary results using synthetic data and patient-wise train/test grouping.

The experiments do not yet establish clinical validity or the benefit of cross-parameter prediction.

## 8. Future Work

- Historical cross-parameter alignment
- Multivariate prediction
- Ablation analysis
- More robust temporal validation