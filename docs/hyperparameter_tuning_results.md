# Hyperparameter Tuning Results

## Model
Random Forest Regressor

## Dataset
Synthea synthetic longitudinal health records

## Tuning Method
GridSearchCV with 3-fold GroupKFold
(patient-wise cross-validation)

## Best Parameters
- n_estimators: 200
- max_depth: 10
- min_samples_split: 5
- min_samples_leaf: 1

## Cross-validation MAE
8.7467

## Test Results
- MAE: 8.8020
- RMSE: 10.9855
- R2: 0.7746

## Observation
Hyperparameter tuning produced a small improvement
over the previous Model C Random Forest model.

## Limitation
Results are preliminary and based on synthetic data.
Clinical validity has not been established.
