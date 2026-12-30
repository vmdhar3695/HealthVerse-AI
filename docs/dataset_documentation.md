# HealthTwin AI – Dataset Documentation

## 1. Overview

HealthTwin AI uses the Synthea Synthetic Patient
Data dataset for longitudinal patient health
monitoring and predictive analysis.

The dataset provides synthetic electronic health
records containing patient demographics, medical
encounters, observations, conditions and medications.

## 2. Dataset Version

- Dataset: Synthea
- Version: 4.0.0
- Data type: Synthetic Electronic Health Records
- Main objective: Longitudinal health analysis and
  personalized health measurement forecasting.

## 3. Dataset Statistics

| Dataset File | Records | Columns |
|---|---:|---:|
| Patients | 1,171 | 25 |
| Encounters | 53,346 | 15 |
| Observations | 299,697 | 8 |
| Conditions | 8,376 | 6 |
| Medications | 42,989 | 13 |

## 4. Data Cleaning

- Removed 442 exact duplicate observation rows.
- Final cleaned observation records: 299,255.
- Identified 129 unique health parameter descriptions.
- Examined missing values and potential outliers.
- Preserved missing encounter information rather
  than generating artificial encounter IDs.

## 5. Selected Health Parameters

1. Glucose
2. HbA1c
3. Systolic Blood Pressure
4. Diastolic Blood Pressure
5. Body Mass Index (BMI)
6. Heart Rate
7. Creatinine
8. Total Cholesterol

## 6. Research Purpose

The selected parameters are used to investigate
individual health trends and future health
measurement forecasting using longitudinal records.

## 7. Dataset Limitation

Synthea provides synthetic patient records.
Therefore, experimental results should not be
interpreted as validated clinical outcomes.
