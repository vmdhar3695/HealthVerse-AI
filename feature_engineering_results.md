# Feature Engineering Experiment

## Objective
To evaluate whether engineered historical glucose
features improve cross-parameter glucose prediction.

## Model B
Original 24 cross-parameter features.

## Model C
Model B features + four engineered features:
- Previous third glucose reading
- Rolling mean
- Rolling standard deviation
- Glucose change

## Observation
Feature engineering improved Linear Regression
performance noticeably.

Random Forest showed only marginal improvement.

## Best Result
Model C - Random Forest

MAE: 8.8391
RMSE: 11.0903
R2: 0.7702

## Limitation
This is a preliminary experiment using synthetic
Synthea data and a patient-wise split.
Clinical validity is not established.
