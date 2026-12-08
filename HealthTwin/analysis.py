
import pandas as pd
import os
import matplotlib.pyplot as plt

# ---------------------------------
# 1. FOLDER SETUP
# ---------------------------------

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
DATA_FOLDER = os.path.join(BASE_DIR, "Data")
OUTPUT_FOLDER = os.path.join(BASE_DIR, "Outputs")

os.makedirs(OUTPUT_FOLDER, exist_ok=True)

files = [
    "patients.csv",
    "encounters.csv",
    "observations.csv",
    "conditions.csv",
    "medications.csv"
]

datasets = {}
quality_reports = []

# ---------------------------------
# 2. DATASET OVERVIEW
# ---------------------------------

print("\n========== DATASET OVERVIEW ==========")

for file in files:

    path = os.path.join(DATA_FOLDER, file)

    if not os.path.exists(path):
        print(f"\n{file} NOT FOUND")
        continue

    try:
        df = pd.read_csv(path)
        datasets[file] = df

        print("\n===================================")
        print("FILE:", file)
        print("===================================")

        print("Total Records:", len(df))
        print("Total Columns:", len(df.columns))

        print("\nColumn Names:")
        print(df.columns.tolist())

        print("\nFirst 5 Records:")
        print(df.head())

        print("\nMissing Values:")
        print(df.isnull().sum())

        print("\nDuplicate Rows:", df.duplicated().sum())

        # ---------------------------------
        # 3. DATA QUALITY REPORT
        # ---------------------------------

        missing_count = df.isnull().sum()
        missing_percent = (missing_count / len(df) * 100) if len(df) else missing_count

        for column in df.columns:
            quality_reports.append({
                "File": file,
                "Column": column,
                "Missing_Count": missing_count[column],
                "Missing_Percentage": round(missing_percent[column], 2),
                "Unique_Values": df[column].nunique(),
                "Data_Type": str(df[column].dtype),
                "Duplicate_Rows": df.duplicated().sum()
            })

    except Exception as e:
        print(f"Error reading {file}: {e}")


# ---------------------------------
# 4. SAVE DATA QUALITY REPORT
# ---------------------------------

if quality_reports:

    quality_df = pd.DataFrame(quality_reports)

    report_path = os.path.join(
        OUTPUT_FOLDER, "data_quality_report.csv"
    )

    quality_df.to_csv(report_path, index=False)

    print("\nData quality report saved:", report_path)


# ---------------------------------
# 5. EDA - PATIENT AGE DISTRIBUTION
# ---------------------------------

if "patients.csv" in datasets:

    patients = datasets["patients.csv"].copy()

    if "BIRTHDATE" in patients.columns:

        patients["BIRTHDATE"] = pd.to_datetime(
            patients["BIRTHDATE"], errors="coerce"
        )

        # Reference date used only for this exploratory analysis.
        reference_date = pd.Timestamp.today().normalize()

        patients["AGE"] = (
            (reference_date - patients["BIRTHDATE"]).dt.days / 365.25
        )

        patients.loc[
            (patients["AGE"] < 0) | (patients["AGE"] > 120),
            "AGE"
        ] = pd.NA

        age_data = patients["AGE"].dropna()

        if not age_data.empty:

            plt.figure(figsize=(8, 5))
            plt.hist(age_data, bins=20, edgecolor="black")
            plt.title("Patient Age Distribution")
            plt.xlabel("Age")
            plt.ylabel("Number of Patients")
            plt.tight_layout()

            plt.savefig(
                os.path.join(OUTPUT_FOLDER, "age_distribution.png")
            )
            plt.close()

            print("\nAge distribution graph saved.")


# ---------------------------------
# 6. EDA - GENDER DISTRIBUTION
# ---------------------------------

if "patients.csv" in datasets:

    patients = datasets["patients.csv"]

    if "GENDER" in patients.columns:

        gender_counts = patients["GENDER"].dropna().value_counts()

        if not gender_counts.empty:

            plt.figure(figsize=(7, 5))
            gender_counts.plot(kind="bar", edgecolor="black")
            plt.title("Patient Gender Distribution")
            plt.xlabel("Gender")
            plt.ylabel("Number of Patients")
            plt.xticks(rotation=0)
            plt.tight_layout()

            plt.savefig(
                os.path.join(OUTPUT_FOLDER, "gender_distribution.png")
            )
            plt.close()

            print("Gender distribution graph saved.")


# ---------------------------------
# 7. EDA - TOP 10 CONDITIONS
# ---------------------------------

if "conditions.csv" in datasets:

    conditions = datasets["conditions.csv"]

    if "DESCRIPTION" in conditions.columns:

        condition_counts = (
            conditions["DESCRIPTION"]
            .dropna()
            .value_counts()
            .head(10)
        )

        if not condition_counts.empty:

            plt.figure(figsize=(10, 6))
            condition_counts.sort_values().plot(
                kind="barh", edgecolor="black"
            )

            plt.title("Top 10 Common Conditions")
            plt.xlabel("Number of Records")
            plt.ylabel("Condition")
            plt.tight_layout()

            plt.savefig(
                os.path.join(OUTPUT_FOLDER, "top_conditions.png")
            )
            plt.close()

            print("Top conditions graph saved.")


# ---------------------------------
# 8. EDA - OBSERVATION VALUES
# ---------------------------------

if "observations.csv" in datasets:

    observations = datasets["observations.csv"].copy()

    if "VALUE" in observations.columns:

        observations["VALUE_NUMERIC"] = pd.to_numeric(
            observations["VALUE"], errors="coerce"
        )

        values = observations["VALUE_NUMERIC"].dropna()

        if not values.empty:

            plt.figure(figsize=(8, 5))
            plt.hist(values, bins=30, edgecolor="black")

            plt.title("Observation Values Distribution")
            plt.xlabel("Observation Value")
            plt.ylabel("Frequency")
            plt.tight_layout()

            plt.savefig(
                os.path.join(OUTPUT_FOLDER, "observation_distribution.png")
            )
            plt.close()

            print("Observation distribution graph saved.")


# ---------------------------------
# 9. FINAL STATUS
# ---------------------------------

print("\n========== ANALYSIS COMPLETED ==========")
print("Reports and graphs are available in:", OUTPUT_FOLDER)

import pandas as pd
import os

folder = "Data"

files = [
    "patients.csv",
    "encounters.csv",
    "observations.csv",
    "conditions.csv",
    "medications.csv"
]

for file in files:
    path = os.path.join(folder, file)

    if os.path.exists(path):
        df = pd.read_csv(path)

        print("\n========================")
        print("FILE:", file)
        print("========================")

        print("Total rows:", len(df))
        print("Exact duplicate rows:", df.duplicated().sum())

        duplicates = df[df.duplicated(keep=False)]

        print("\nDuplicate records:")
        print(duplicates.head(10))

        # Check duplicate IDs if an ID column exists
        if "Id" in df.columns:
            print("\nDuplicate IDs:", df["Id"].duplicated().sum())



# =====================================
# STEP 2: DATA CLEANING
# =====================================

clean_folder = "Cleaned_Data"
os.makedirs(clean_folder, exist_ok=True)

print("\n========== DATA CLEANING ==========")

for file in files:

    path = os.path.join(folder, file)

    if not os.path.exists(path):
        continue

    df = pd.read_csv(path)

    original_rows = len(df)

    # Remove exact duplicate rows
    df = df.drop_duplicates()

    removed_rows = original_rows - len(df)

    # Convert date columns into datetime format
    for col in df.columns:
        if col.upper() in ["BIRTHDATE", "DEATHDATE",
                           "START", "STOP", "DATE"]:
            df[col] = pd.to_datetime(
                df[col], errors="coerce", utc=True
            )

    # Save cleaned dataset separately
    output_path = os.path.join(clean_folder, file)
    df.to_csv(output_path, index=False)

    print("\nFile:", file)
    print("Original Rows:", original_rows)
    print("Duplicates Removed:", removed_rows)
    print("Cleaned Rows:", len(df))
    print("Saved:", output_path)

print("\nData Cleaning Completed!")


import pandas as pd
import os

folder = "Cleaned_Data"
output_folder = "Outputs"

os.makedirs(output_folder, exist_ok=True)

report = []

for file in os.listdir(folder):

    if file.endswith(".csv"):

        path = os.path.join(folder, file)
        df = pd.read_csv(path)

        print("\n==========================")
        print("FILE:", file)
        print("==========================")

        for column in df.columns:

            missing_count = df[column].isnull().sum()

            missing_percentage = (
                missing_count / len(df)
            ) * 100

            print(
                column,
                "Missing:",
                missing_count,
                "Percentage:",
                round(missing_percentage, 2),
                "%"
            )

            report.append({
                "File": file,
                "Column": column,
                "Missing_Count": missing_count,
                "Missing_Percentage": round(
                    missing_percentage, 2
                )
            })

report_df = pd.DataFrame(report)

report_df.to_csv(
    os.path.join(output_folder, "missing_values_report.csv"),
    index=False
)

print("\nMissing Values Analysis Completed!")
print("Report saved in Outputs folder.")



# ==========================================
# DATA TYPE CONVERSION AND VALIDATION
# ==========================================

import pandas as pd
import os

input_folder = "Cleaned_Data"
output_folder = "Preprocessed_Data"

os.makedirs(output_folder, exist_ok=True)

date_columns = {
    "patients.csv": ["BIRTHDATE", "DEATHDATE"],
    "encounters.csv": ["START", "STOP"],
    "observations.csv": ["DATE"],
    "conditions.csv": ["START", "STOP"],
    "medications.csv": ["START", "STOP"]
}

for file, columns in date_columns.items():

    path = os.path.join(input_folder, file)

    if not os.path.exists(path):
        print(file, "NOT FOUND")
        continue

    df = pd.read_csv(path)

    print("\n==============================")
    print("FILE:", file)
    print("==============================")

    for column in columns:

        if column in df.columns:

            original_missing = df[column].isnull().sum()

            df[column] = pd.to_datetime(
                df[column],
                errors="coerce"
            )

            converted_missing = df[column].isnull().sum()

            invalid_dates = converted_missing - original_missing

            print("Column:", column)
            print("Missing values:", original_missing)
            print("Invalid dates:", max(0, invalid_dates))

    output_path = os.path.join(output_folder, file)

    df.to_csv(output_path, index=False)

    print("Saved:", output_path)

print("\nDate Conversion and Validation Completed!")


import pandas as pd

patients = pd.read_csv("Cleaned_Data/patients.csv")
observations = pd.read_csv("Cleaned_Data/observations.csv")

print("PATIENTS COLUMNS:")
print(patients.columns.tolist())

print("\nOBSERVATIONS COLUMNS:")
print(observations.columns.tolist())

print("\nOBSERVATION TYPES:")
print(observations["DESCRIPTION"].value_counts().head(15))

# ==========================================
# EXPLORATORY DATA ANALYSIS (EDA)
# ==========================================

import pandas as pd
import matplotlib.pyplot as plt
import os

# Select dataset folder
if os.path.exists("Preprocessed_Data/patients.csv"):
    data_folder = "Preprocessed_Data"
else:
    data_folder = "Cleaned_Data"

output_folder = "Outputs"
os.makedirs(output_folder, exist_ok=True)

# Load datasets
patients = pd.read_csv(os.path.join(data_folder, "patients.csv"))
observations = pd.read_csv(os.path.join(data_folder, "observations.csv"))
conditions = pd.read_csv(os.path.join(data_folder, "conditions.csv"))

print("\n========== EDA STARTED ==========")

# 1. Gender Distribution
gender_counts = patients["GENDER"].value_counts()

plt.figure(figsize=(7, 5))
gender_counts.plot(kind="bar")
plt.title("Patient Gender Distribution")
plt.xlabel("Gender")
plt.ylabel("Number of Patients")
plt.tight_layout()
plt.savefig(os.path.join(output_folder, "eda_gender_distribution.png"))
plt.close()

# 2. Top 10 Common Conditions
top_conditions = conditions["DESCRIPTION"].value_counts().head(10)

plt.figure(figsize=(10, 6))
top_conditions.sort_values().plot(kind="barh")
plt.title("Top 10 Common Health Conditions")
plt.xlabel("Number of Records")
plt.ylabel("Condition")
plt.tight_layout()
plt.savefig(os.path.join(output_folder, "eda_top_conditions.png"))
plt.close()

# 3. Observation Type Distribution
observation_counts = observations["DESCRIPTION"].value_counts().head(10)

plt.figure(figsize=(10, 6))
observation_counts.sort_values().plot(kind="barh")
plt.title("Top 10 Health Observations")
plt.xlabel("Number of Records")
plt.ylabel("Observation")
plt.tight_layout()
plt.savefig(os.path.join(output_folder, "eda_observation_types.png"))
plt.close()

# 4. Blood Pressure Analysis
bp = observations[
    observations["DESCRIPTION"].isin([
        "Systolic Blood Pressure",
        "Diastolic Blood Pressure"
    ])
].copy()

bp["VALUE"] = pd.to_numeric(bp["VALUE"], errors="coerce")
bp = bp.dropna(subset=["VALUE"])

plt.figure(figsize=(8, 5))

for name, group in bp.groupby("DESCRIPTION"):
    plt.hist(group["VALUE"], bins=30, alpha=0.5, label=name)

plt.title("Blood Pressure Value Distribution")
plt.xlabel("Blood Pressure Value")
plt.ylabel("Frequency")
plt.legend()
plt.tight_layout()
plt.savefig(os.path.join(output_folder, "eda_blood_pressure.png"))
plt.close()

# 5. Heart Rate Distribution
heart_rate = observations[
    observations["DESCRIPTION"] == "Heart rate"
].copy()

heart_rate["VALUE"] = pd.to_numeric(
    heart_rate["VALUE"], errors="coerce"
)
heart_rate = heart_rate.dropna(subset=["VALUE"])

plt.figure(figsize=(8, 5))
plt.hist(heart_rate["VALUE"], bins=30)
plt.title("Heart Rate Distribution")
plt.xlabel("Heart Rate")
plt.ylabel("Frequency")
plt.tight_layout()
plt.savefig(os.path.join(output_folder, "eda_heart_rate.png"))
plt.close()

print("\nEDA Completed Successfully!")
print("Graphs saved in Outputs folder.")
print("Number of patients:", len(patients))
print("Number of observations:", len(observations))
print("Number of conditions:", len(conditions))

# =====================================
# M1.1 - DATASET COVERAGE ANALYSIS
# =====================================

import pandas as pd
import os

data_folder = "Preprocessed_Data"

if not os.path.exists(data_folder):
    data_folder = "Cleaned_Data"

patients = pd.read_csv(
    os.path.join(data_folder, "patients.csv")
)

observations = pd.read_csv(
    os.path.join(data_folder, "observations.csv")
)

total_patients = patients["Id"].nunique()

health_parameters = [
    "Systolic Blood Pressure",
    "Diastolic Blood Pressure",
    "Heart rate",
    "Body Mass Index",
    "Body Height",
    "Body Weight"
]

print("\n========== M1 DATASET COVERAGE ==========")

print("Total Patients:", total_patients)

for parameter in health_parameters:

    records = observations[
        observations["DESCRIPTION"] == parameter
    ]

    covered_patients = records["PATIENT"].nunique()

    coverage = (
        covered_patients / total_patients
    ) * 100 if total_patients > 0 else 0

    print("\nParameter:", parameter)
    print("Patients Covered:", covered_patients)
    print("Coverage:", round(coverage, 2), "%")

print("\nCoverage Analysis Completed!")

print("\n========== ALL HEALTH PARAMETERS ==========")

print(observations["DESCRIPTION"].value_counts().to_string())

print("\nTotal Unique Parameters:",
      observations["DESCRIPTION"].nunique())

print("\n===== LONGITUDINAL DATA ANALYSIS =====")

parameters = [
    "Glucose",
    "Hemoglobin A1c/Hemoglobin.total in Blood",
    "Systolic Blood Pressure",
    "Diastolic Blood Pressure"
]

for parameter in parameters:

    data = observations[
        observations["DESCRIPTION"] == parameter
    ]

    repeated = data.groupby("PATIENT")["DATE"].nunique()

    print("\nParameter:", parameter)
    print("Patients with records:", data["PATIENT"].nunique())
    print("Patients with multiple dates:", (repeated > 1).sum())

    print("\n========== MISSING VALUES ANALYSIS ==========")

# Missing values in each column
missing = observations.isnull().sum()

# Missing percentage
missing_percentage = (missing / len(observations)) * 100

# Display results
missing_report = pd.DataFrame({
    "Missing Values": missing,
    "Missing Percentage": missing_percentage.round(2)
})

print(missing_report)

# Total missing values
print("\nTotal Missing Values:", observations.isnull().sum().sum())

# Total observations
print("Total Observations:", len(observations))
print("\n===== MISSING VALUES BY HEALTH PARAMETER =====")

missing_by_parameter = observations[
    observations["UNITS"].isnull()
].groupby("DESCRIPTION").size().sort_values(ascending=False)

print(missing_by_parameter.to_string())
print("\n===== MISSING ENCOUNTER BY PARAMETER =====")

missing_encounter = observations[
    observations["ENCOUNTER"].isnull()
].groupby("DESCRIPTION").size().sort_values(ascending=False)

print(missing_encounter.head(20).to_string())

print("\nTotal parameters affected:",
      missing_encounter.count())
print("\n===== DALY QALY QOLS SAMPLE =====")

selected = ["DALY", "QALY", "QOLS"]

print(
    observations[
        observations["DESCRIPTION"].isin(selected)
    ][["DATE", "PATIENT", "ENCOUNTER",
       "DESCRIPTION", "VALUE", "UNITS", "TYPE"]]
    .head(15).to_string(index=False)
)
print("\n===== DALY QALY QOLS PATIENT ANALYSIS =====")

selected = ["DALY", "QALY", "QOLS"]

for parameter in selected:
    data = observations[
        observations["DESCRIPTION"] == parameter
    ]

    print("\nParameter:", parameter)
    print("Total Records:", len(data))
    print("Unique Patients:", data["PATIENT"].nunique())
    print("Unique Dates:", data["DATE"].nunique())
    print("\n===== PATIENT FOLLOW-UP DURATION ANALYSIS =====")

parameters = [
    "Glucose",
    "Hemoglobin A1c/Hemoglobin.total in Blood",
    "Systolic Blood Pressure",
    "Diastolic Blood Pressure"
]

for parameter in parameters:

    data = observations[
        observations["DESCRIPTION"] == parameter
    ].copy()

    data["DATE"] = pd.to_datetime(data["DATE"])

    patient_duration = data.groupby("PATIENT")["DATE"].agg(
        ["min", "max"]
    )

    patient_duration["Duration_Years"] = (
        patient_duration["max"] - patient_duration["min"]
    ).dt.days / 365.25

    print("\nParameter:", parameter)
    print("Patients:", len(patient_duration))
    print("Minimum Follow-up (Years):",
          round(patient_duration["Duration_Years"].min(), 2))
    print("Maximum Follow-up (Years):",
          round(patient_duration["Duration_Years"].max(), 2))
    print("Average Follow-up (Years):",
          round(patient_duration["Duration_Years"].mean(), 2))
print("\n===== FINAL CLEANED DATA VALIDATION =====")

print("Total Observations:", len(observations))

print("Exact Duplicate Rows:",
      observations.duplicated().sum())

print("\nMissing Values:")
print(observations.isnull().sum())

print("\nTotal Missing Cells:",
      observations.isnull().sum().sum())
print("\n===== SELECTED PARAMETER VALUE CHECK =====")

selected_parameters = [
    "Glucose",
    "Hemoglobin A1c/Hemoglobin.total in Blood",
    "Systolic Blood Pressure",
    "Diastolic Blood Pressure",
    "Body Mass Index",
    "Heart rate",
    "Creatinine",
    "Total Cholesterol"
]

for parameter in selected_parameters:

    data = observations[
        observations["DESCRIPTION"] == parameter
    ].copy()

    data["VALUE_NUMERIC"] = pd.to_numeric(
        data["VALUE"], errors="coerce"
    )

    print("\nParameter:", parameter)
    print("Records:", len(data))
    print("Numeric Values:", data["VALUE_NUMERIC"].notna().sum())
    print("Units:", data["UNITS"].dropna().unique()[:5])
    print("\n===== HEALTH PARAMETER RANGE CHECK =====")

parameter_ranges = {
    "Glucose": (0, 1000),
    "Hemoglobin A1c/Hemoglobin.total in Blood": (0, 30),
    "Systolic Blood Pressure": (0, 300),
    "Diastolic Blood Pressure": (0, 200),
    "Body Mass Index": (0, 100),
    "Heart rate": (0, 300),
    "Creatinine": (0, 30),
    "Total Cholesterol": (0, 1000)
}

for parameter, (minimum, maximum) in parameter_ranges.items():

    data = observations[
        observations["DESCRIPTION"] == parameter
    ].copy()

    data["VALUE_NUMERIC"] = pd.to_numeric(
        data["VALUE"], errors="coerce"
    )

    invalid = data[
        (data["VALUE_NUMERIC"] < minimum) |
        (data["VALUE_NUMERIC"] > maximum)
    ]

    print("\nParameter:", parameter)
    print("Total Records:", len(data))
    print("Minimum Value:", data["VALUE_NUMERIC"].min())
    print("Maximum Value:", data["VALUE_NUMERIC"].max())
    print("Potential Outliers:", len(invalid))
print("\n===== CREATININE OUTLIER INVESTIGATION =====")

creatinine = observations[
    observations["DESCRIPTION"] == "Creatinine"
].copy()

creatinine["VALUE_NUMERIC"] = pd.to_numeric(
    creatinine["VALUE"], errors="coerce"
)

outliers = creatinine[
    creatinine["VALUE_NUMERIC"] > 30
]

print("Total Potential Outliers:", len(outliers))

print("\nOutlier Records:")
print(
    outliers[
        ["DATE", "PATIENT", "VALUE", "UNITS", "TYPE"]
    ].to_string(index=False)
)
print("\n===== CREATININE SOURCE VERIFICATION =====")

creatinine = observations[
    observations["DESCRIPTION"] == "Creatinine"
].copy()

creatinine["VALUE_NUMERIC"] = pd.to_numeric(
    creatinine["VALUE"], errors="coerce"
)

print("\nAll Creatinine Value Statistics:")
print(creatinine["VALUE_NUMERIC"].describe())

print("\nCreatinine LOINC Codes:")
print(creatinine["CODE"].value_counts(dropna=False))

print("\nOutlier Details:")

outliers = creatinine[
    creatinine["VALUE_NUMERIC"] > 30
]

print(
    outliers[
        ["DATE", "PATIENT", "ENCOUNTER",
         "CODE", "VALUE", "UNITS", "TYPE"]
    ].to_string(index=False)
)

print("\nOutlier Count by Patient:")
print(outliers.groupby("PATIENT").size())
print("\n===== CREATININE OUTLIER FLAGGING =====")

observations["VALUE_NUMERIC"] = pd.to_numeric(
    observations["VALUE"], errors="coerce"
)

observations["POTENTIAL_OUTLIER"] = False

mask = (
    (observations["DESCRIPTION"] == "Creatinine") &
    (observations["VALUE_NUMERIC"] > 30)
)

observations.loc[mask, "POTENTIAL_OUTLIER"] = True

print("Total Records:", len(observations))
print("Flagged Creatinine Records:", mask.sum())
print("Original Records Preserved:", len(observations))

outlier_report = observations.loc[mask].copy()

outlier_report.to_csv(
    os.path.join(OUTPUT_FOLDER, "creatinine_outlier_report.csv"),
    index=False
)

print("Outlier report saved successfully.")

print("Outlier report saved successfully.")
print("\n===== HEALTH PARAMETER NORMALIZATION =====")

selected_parameters = [
    "Glucose",
    "Hemoglobin A1c/Hemoglobin.total in Blood",
    "Systolic Blood Pressure",
    "Diastolic Blood Pressure",
    "Body Mass Index",
    "Heart rate",
    "Creatinine",
    "Total Cholesterol"
]

normalized_data = observations[
    observations["DESCRIPTION"].isin(selected_parameters)
].copy()

normalized_data["VALUE_NUMERIC"] = pd.to_numeric(
    normalized_data["VALUE"], errors="coerce"
)

normalized_data["NORMALIZED_VALUE"] = (
    normalized_data.groupby("DESCRIPTION")["VALUE_NUMERIC"]
    .transform(
        lambda x: (x - x.min()) / (x.max() - x.min())
    )
)

print("Selected Parameters:", len(selected_parameters))
print("Total Records:", len(normalized_data))

print("\nNormalized Value Summary:")
print(
    normalized_data.groupby("DESCRIPTION")[
        "NORMALIZED_VALUE"
    ].agg(["min", "max", "mean"])
)

normalized_data.to_csv(
    os.path.join(OUTPUT_FOLDER, "normalized_health_data.csv"),
    index=False
)

print("\nNormalized dataset saved successfully.")
print("\n===== LONGITUDINAL FEATURE EXTRACTION =====")

longitudinal_data = normalized_data.copy()

longitudinal_data["DATE"] = pd.to_datetime(
    longitudinal_data["DATE"]
)

longitudinal_data = longitudinal_data.sort_values(
    ["PATIENT", "DESCRIPTION", "DATE"]
)

patient_features = longitudinal_data.groupby(
    ["PATIENT", "DESCRIPTION"]
).agg(
    AVERAGE_VALUE=("VALUE_NUMERIC", "mean"),
    MIN_VALUE=("VALUE_NUMERIC", "min"),
    MAX_VALUE=("VALUE_NUMERIC", "max"),
    LATEST_VALUE=("VALUE_NUMERIC", "last"),
    OBSERVATION_COUNT=("VALUE_NUMERIC", "count"),
    FIRST_DATE=("DATE", "min"),
    LAST_DATE=("DATE", "max")
).reset_index()

print("Total Patient-Parameter Records:", len(patient_features))

print("\nSample Features:")
print(patient_features.head(10))

patient_features.to_csv(
    os.path.join(
        OUTPUT_FOLDER,
        "longitudinal_patient_features.csv"
    ),
    index=False
)

print("\nLongitudinal features saved successfully.")
print("\n===== PATIENT HEALTH TREND ANALYSIS =====")

trend_data = longitudinal_data.sort_values(
    ["PATIENT", "DESCRIPTION", "DATE"]
)

trend_features = trend_data.groupby(
    ["PATIENT", "DESCRIPTION"]
).agg(
    FIRST_VALUE=("VALUE_NUMERIC", "first"),
    LATEST_VALUE=("VALUE_NUMERIC", "last"),
    FIRST_DATE=("DATE", "first"),
    LAST_DATE=("DATE", "last")
).reset_index()

trend_features["DAYS"] = (
    trend_features["LAST_DATE"] -
    trend_features["FIRST_DATE"]
).dt.total_seconds() / 86400

trend_features["VALUE_CHANGE"] = (
    trend_features["LATEST_VALUE"] -
    trend_features["FIRST_VALUE"]
)

trend_features["CHANGE_PER_YEAR"] = (
    trend_features["VALUE_CHANGE"] /
    (trend_features["DAYS"] / 365.25)
)

trend_features.loc[
    trend_features["DAYS"] <= 0,
    "CHANGE_PER_YEAR"
] = float("nan")

trend_features["TREND"] = "Stable"

trend_features.loc[
    trend_features["VALUE_CHANGE"] > 0,
    "TREND"
] = "Increasing"

trend_features.loc[
    trend_features["VALUE_CHANGE"] < 0,
    "TREND"
] = "Decreasing"

print("Total Trend Records:", len(trend_features))

print("\nTrend Distribution:")
print(trend_features["TREND"].value_counts())

print("\nSample Trend Results:")
print(trend_features.head(10))

trend_features.to_csv(
    os.path.join(
        OUTPUT_FOLDER,
        "patient_health_trends.csv"
    ),
    index=False
)

print("\nPatient health trends saved successfully.")
print("\n===== PARAMETER-WISE TREND DISTRIBUTION =====")

trend_summary = pd.crosstab(
    trend_features["DESCRIPTION"],
    trend_features["TREND"]
)

print(trend_summary)

trend_summary.to_csv(
    os.path.join(
        OUTPUT_FOLDER,
        "parameter_wise_trend_summary.csv"
    )
)

print("\nParameter-wise trend summary saved successfully.")
import matplotlib.pyplot as plt

trend_summary.plot(
    kind="bar",
    figsize=(12, 6)
)

plt.title("Parameter-wise Health Trend Distribution")
plt.xlabel("Health Parameters")
plt.ylabel("Number of Patient-Parameter Records")
plt.xticks(rotation=45, ha="right")
plt.legend(title="Trend")
plt.tight_layout()

plt.savefig(
    os.path.join(OUTPUT_FOLDER, "parameter_wise_trend_chart.png")
)

plt.show()
print("\n===== LINEAR TREND SLOPE ANALYSIS =====")

slope_results = []

for (patient, parameter), group in longitudinal_data.groupby(
    ["PATIENT", "DESCRIPTION"]
):
    group = group.sort_values("DATE").copy()

    group["DATE"] = pd.to_datetime(group["DATE"])

    group = group.dropna(subset=["DATE", "VALUE_NUMERIC"])

    if group["DATE"].nunique() < 2:
        continue

    x = (
        group["DATE"] - group["DATE"].min()
    ).dt.total_seconds() / 86400

    y = group["VALUE_NUMERIC"]

    x_mean = x.mean()
    y_mean = y.mean()

    denominator = ((x - x_mean) ** 2).sum()

    if denominator == 0:
        continue

    slope = (
        ((x - x_mean) * (y - y_mean)).sum()
        / denominator
    )

    slope_per_year = slope * 365.25

    if slope_per_year > 0:
        trend = "Increasing"
    elif slope_per_year < 0:
        trend = "Decreasing"
    else:
        trend = "Stable"

    slope_results.append({
        "PATIENT": patient,
        "DESCRIPTION": parameter,
        "SLOPE_PER_YEAR": slope_per_year,
        "TREND": trend,
        "OBSERVATION_COUNT": len(group)
    })

slope_features = pd.DataFrame(slope_results)

slope_features.to_csv(
    os.path.join(OUTPUT_FOLDER, "linear_trend_analysis.csv"),
    index=False
)

print("Total patient-parameter trends:", len(slope_features))

print("\n===== LINEAR TREND DISTRIBUTION =====")
print(slope_features["TREND"].value_counts())

print("\nLinear trend analysis saved successfully.")
print("\n===== PARAMETER-WISE LINEAR TREND =====")

linear_summary = pd.crosstab(
    slope_features["DESCRIPTION"],
    slope_features["TREND"]
)

print(linear_summary)

linear_summary.to_csv(
    os.path.join(
        OUTPUT_FOLDER,
        "parameter_wise_linear_trend.csv"
    )
)

print("\nParameter-wise linear trend saved successfully.")
print("\n===== FINAL DATA QUALITY SUMMARY =====")

source_columns = [
    "DATE", "PATIENT", "ENCOUNTER", "CODE",
    "DESCRIPTION", "VALUE", "UNITS", "TYPE"
]

source_data = observations[source_columns].copy()

total_rows = len(source_data)
total_cells = source_data.size

missing_cells = source_data.isnull().sum().sum()

quality_report = pd.DataFrame({
    "METRIC": [
        "Total Observation Records",
        "Original Dataset Columns",
        "Unique Patients",
        "Unique Health Parameters",
        "Missing Cells",
        "Missing Data Percentage",
        "Duplicate Records",
        "Missing Encounter IDs",
        "Missing Units",
        "Missing Values",
        "Potential Creatinine Outliers"
    ],
    "RESULT": [
        total_rows,
        len(source_columns),
        source_data["PATIENT"].nunique(),
        source_data["DESCRIPTION"].nunique(),
        missing_cells,
        round(missing_cells / total_cells * 100, 2),
        source_data.duplicated().sum(),
        source_data["ENCOUNTER"].isnull().sum(),
        source_data["UNITS"].isnull().sum(),
        source_data["VALUE"].isnull().sum(),
        24
    ]
})

quality_report.to_csv(
    os.path.join(
        OUTPUT_FOLDER,
        "final_data_quality_summary.csv"
    ),
    index=False
)

print(quality_report.to_string(index=False))
# ===== CHECK DISEASE LABELS FOR HEALTH TWIN =====

conditions_path = os.path.join(
    os.path.dirname(__file__),
    "data",
    "conditions.csv"
)

conditions_df = pd.read_csv(conditions_path)

print("\n===== AVAILABLE CONDITION COLUMNS =====")
print(conditions_df.columns.tolist())

targets = {
    "Heart Failure": ["heart failure"],
    "Diabetes": ["diabetes"],
    "Chronic Kidney Disease": [
        "chronic kidney disease",
        "chronic renal"
    ],
    "Stroke": ["stroke", "cerebrovascular"]
}

print("\n===== TARGET DISEASE AVAILABILITY =====")

for disease, keywords in targets.items():

    matched = conditions_df[
        conditions_df["DESCRIPTION"].str.contains(
            "|".join(keywords),
            case=False,
            na=False
        )
    ]

    print(f"\nDisease: {disease}")
    print("Records:", len(matched))
    print("Unique patients:", matched["PATIENT"].nunique())

    if len(matched) > 0:
        print("Available descriptions:")
        print(matched["DESCRIPTION"].value_counts().head(10))
    print("\n===== EXACT DIABETES PATIENT ANALYSIS =====")

diabetes_records = conditions_df[
    conditions_df["DESCRIPTION"].str.contains(
        r"^Diabetes$", case=False, na=False
    )
]

prediabetes_records = conditions_df[
    conditions_df["DESCRIPTION"].str.contains(
        "Prediabetes", case=False, na=False
    )
]

print("Exact Diabetes records:", len(diabetes_records))
print("Exact Diabetes patients:", diabetes_records["PATIENT"].nunique())

print("Prediabetes records:", len(prediabetes_records))
print("Prediabetes patients:", prediabetes_records["PATIENT"].nunique())

print("\nConditions columns:")
print(conditions_df.columns.tolist())
import os
import pandas as pd

data_folder = os.path.join(os.path.dirname(__file__), "data")

conditions_df = pd.read_csv(
    os.path.join(data_folder, "conditions.csv")
)

observations_df = pd.read_csv(
    os.path.join(data_folder, "observations.csv")
)

# Convert dates
conditions_df["START"] = pd.to_datetime(
    conditions_df["START"], errors="coerce", utc=True
)

observations_df["DATE"] = pd.to_datetime(
    observations_df["DATE"], errors="coerce", utc=True
)

# Exact Diabetes patients
diabetes = conditions_df[
    conditions_df["DESCRIPTION"].str.strip().str.lower() == "diabetes"
].copy()

# Prediabetes patients
prediabetes = conditions_df[
    conditions_df["DESCRIPTION"].str.contains(
        "prediabetes", case=False, na=False
    )
].copy()

def check_prior_records(disease_df, disease_name):

    print(f"\n===== {disease_name} PRIOR HEALTH RECORDS =====")

    diagnosis_dates = (
        disease_df.groupby("PATIENT")["START"].min().dropna()
    )

    patients_with_records = 0
    patients_without_records = 0
    total_prior_records = 0

    for patient, diagnosis_date in diagnosis_dates.items():

        patient_records = observations_df[
            (observations_df["PATIENT"] == patient) &
            (observations_df["DATE"] < diagnosis_date)
        ]

        if len(patient_records) > 0:
            patients_with_records += 1
            total_prior_records += len(patient_records)
        else:
            patients_without_records += 1

    print("Total patients:", len(diagnosis_dates))
    print("Patients with prior observations:", patients_with_records)
    print("Patients without prior observations:", patients_without_records)
    print("Total prior observation records:", total_prior_records)


check_prior_records(diabetes, "DIABETES")
check_prior_records(prediabetes, "PREDIABETES")
print("\n===== DIABETES PRIOR DATA QUALITY =====")

diabetes_prior_summary = []

for patient, diagnosis_date in (
    diabetes.groupby("PATIENT")["START"].min().dropna().items()
):

    prior = observations_df[
        (observations_df["PATIENT"] == patient) &
        (observations_df["DATE"] < diagnosis_date)
    ].copy()

    if len(prior) > 0:

        diabetes_prior_summary.append({
            "PATIENT": patient,
            "PRIOR_RECORDS": len(prior),
            "UNIQUE_DATES": prior["DATE"].nunique(),
            "UNIQUE_PARAMETERS": prior["DESCRIPTION"].nunique(),
            "FIRST_DATE": prior["DATE"].min(),
            "LAST_DATE": prior["DATE"].max()
        })

summary_df = pd.DataFrame(diabetes_prior_summary)

print(summary_df.to_string(index=False))

print("\nTotal patients:", len(summary_df))
print(
    "Patients with multiple observation dates:",
    (summary_df["UNIQUE_DATES"] >= 2).sum()
)

print(
    "Patients with multiple health parameters:",
    (summary_df["UNIQUE_PARAMETERS"] >= 2).sum()
)

summary_df.to_csv(
    os.path.join(OUTPUT_FOLDER, "diabetes_prior_data_quality.csv"),
    index=False
)

print("\nReport saved successfully.")
print("\n===== SELECTED 8 PARAMETERS IN DIABETES PRIOR DATA =====")

selected_parameters = [
    "Glucose",
    "Hemoglobin A1c/Hemoglobin.total in Blood",
    "Systolic Blood Pressure",
    "Diastolic Blood Pressure",
    "Body Mass Index",
    "Heart rate",
    "Creatinine",
    "Total Cholesterol"
]

parameter_results = []

for parameter in selected_parameters:

    patients_found = 0
    total_records = 0

    for patient, diagnosis_date in (
        diabetes.groupby("PATIENT")["START"].min().dropna().items()
    ):

        prior = observations_df[
            (observations_df["PATIENT"] == patient) &
            (observations_df["DATE"] < diagnosis_date) &
            (observations_df["DESCRIPTION"] == parameter)
        ]

        if len(prior) > 0:
            patients_found += 1
            total_records += len(prior)

    parameter_results.append({
        "PARAMETER": parameter,
        "PATIENTS_AVAILABLE": patients_found,
        "TOTAL_RECORDS": total_records
    })

parameter_results_df = pd.DataFrame(parameter_results)

print(parameter_results_df.to_string(index=False))

parameter_results_df.to_csv(
    os.path.join(OUTPUT_FOLDER, "diabetes_parameter_availability.csv"),
    index=False
)
print("\n===== PATIENT-WISE PARAMETER COVERAGE =====")

patient_parameter_data = []

diagnosis_dates = (
    diabetes.groupby("PATIENT")["START"].min().dropna()
)

for patient, diagnosis_date in diagnosis_dates.items():

    prior = observations_df[
        (observations_df["PATIENT"] == patient) &
        (observations_df["DATE"] < diagnosis_date) &
        (observations_df["DESCRIPTION"].isin(selected_parameters))
    ]

    available = prior["DESCRIPTION"].unique().tolist()

    row = {
        "PATIENT": patient,
        "PARAMETER_COUNT": len(available),
        "UNIQUE_DATES": prior["DATE"].nunique()
    }

    for parameter in selected_parameters:
        row[parameter] = 1 if parameter in available else 0

    patient_parameter_data.append(row)

coverage_df = pd.DataFrame(patient_parameter_data)

print("\nPatients with 1 or more parameters:",
      (coverage_df["PARAMETER_COUNT"] >= 1).sum())

print("Patients with 4 or more parameters:",
      (coverage_df["PARAMETER_COUNT"] >= 4).sum())

print("Patients with all 8 parameters:",
      (coverage_df["PARAMETER_COUNT"] == 8).sum())

print("\nParameter coverage per patient:")
print(
    coverage_df[
        ["PATIENT", "PARAMETER_COUNT", "UNIQUE_DATES"]
    ].to_string(index=False)
)

coverage_df.to_csv(
    os.path.join(OUTPUT_FOLDER, "diabetes_patient_parameter_coverage.csv"),
    index=False
)
print("\n===== ALL PATIENTS: SELECTED PARAMETER COVERAGE =====")

selected_parameters = [
    "Glucose",
    "Hemoglobin A1c/Hemoglobin.total in Blood",
    "Systolic Blood Pressure",
    "Diastolic Blood Pressure",
    "Body Mass Index",
    "Heart rate",
    "Creatinine",
    "Total Cholesterol"
]

selected_data = observations_df[
    observations_df["DESCRIPTION"].isin(selected_parameters)
].copy()

patient_coverage = (
    selected_data.groupby("PATIENT")
    .agg(
        PARAMETER_COUNT=("DESCRIPTION", "nunique"),
        RECORD_COUNT=("DESCRIPTION", "size"),
        UNIQUE_DATES=("DATE", "nunique")
    )
    .reset_index()
)

print("Total patients with selected parameters:",
      len(patient_coverage))

print("Patients with all 8 parameters:",
      (patient_coverage["PARAMETER_COUNT"] == 8).sum())

print("Patients with 6 or more parameters:",
      (patient_coverage["PARAMETER_COUNT"] >= 6).sum())

print("Patients with 4 or more parameters:",
      (patient_coverage["PARAMETER_COUNT"] >= 4).sum())

print("Patients with 2 or more dates:",
      (patient_coverage["UNIQUE_DATES"] >= 2).sum())

patient_coverage.to_csv(
    os.path.join(OUTPUT_FOLDER, "all_patient_parameter_coverage.csv"),
    index=False
)

print("\nReport saved successfully.")
print("\n===== LONGITUDINAL DATE COVERAGE =====")

date_coverage = (
    selected_data.groupby("PATIENT")
    .agg(
        UNIQUE_DATES=("DATE", "nunique"),
        PARAMETER_COUNT=("DESCRIPTION", "nunique"),
        RECORD_COUNT=("DESCRIPTION", "size")
    )
    .reset_index()
)

for minimum_dates in [2, 3, 5, 10]:

    count = (
        date_coverage["UNIQUE_DATES"] >= minimum_dates
    ).sum()

    print(
        f"Patients with {minimum_dates}+ dates:",
        count
    )

print("\nDate coverage statistics:")
print(date_coverage["UNIQUE_DATES"].describe())

date_coverage.to_csv(
    os.path.join(OUTPUT_FOLDER, "longitudinal_date_coverage.csv"),
    index=False
)
print("\n===== PARAMETER-WISE LONGITUDINAL COVERAGE =====")

parameter_date_coverage = (
    selected_data.groupby(
        ["DESCRIPTION", "PATIENT"]
    )["DATE"]
    .nunique()
    .reset_index(name="UNIQUE_DATES")
)

coverage_summary = (
    parameter_date_coverage.groupby("DESCRIPTION")
    .agg(
        PATIENTS=("PATIENT", "nunique"),
        PATIENTS_2_PLUS_DATES=(
            "UNIQUE_DATES",
            lambda x: (x >= 2).sum()
        ),
        PATIENTS_5_PLUS_DATES=(
            "UNIQUE_DATES",
            lambda x: (x >= 5).sum()
        ),
        AVG_DATES=("UNIQUE_DATES", "mean")
    )
    .reset_index()
)

print(coverage_summary.to_string(index=False))

coverage_summary.to_csv(
    os.path.join(
        OUTPUT_FOLDER,
        "parameter_wise_longitudinal_coverage.csv"
    ),
    index=False
)
print("\n===== PATIENT OBSERVATION DURATION =====")

patient_duration = (
    selected_data.groupby("PATIENT")
    .agg(
        FIRST_DATE=("DATE", "min"),
        LAST_DATE=("DATE", "max"),
        UNIQUE_DATES=("DATE", "nunique")
    )
    .reset_index()
)

patient_duration["DURATION_YEARS"] = (
    patient_duration["LAST_DATE"] -
    patient_duration["FIRST_DATE"]
).dt.days / 365.25

print("Total patients:", len(patient_duration))

for years in [1, 3, 5, 8]:
    count = (
        patient_duration["DURATION_YEARS"] >= years
    ).sum()

    print(f"Patients with {years}+ years:", count)

print("\nDuration statistics:")
print(patient_duration["DURATION_YEARS"].describe())

patient_duration.to_csv(
    os.path.join(
        OUTPUT_FOLDER,
        "patient_observation_duration.csv"
    ),
    index=False
)
print("\n===== MULTI-PARAMETER PREDICTION FEASIBILITY =====")

prediction_results = []

for parameter in selected_parameters:

    parameter_data = selected_data[
        selected_data["DESCRIPTION"] == parameter
    ].copy()

    eligible_patients = 0
    total_patients = parameter_data["PATIENT"].nunique()

    for patient, group in parameter_data.groupby("PATIENT"):

        dates = sorted(group["DATE"].dropna().unique())

        # Minimum 3 different dates required
        if len(dates) < 3:
            continue

        split_index = int(len(dates) * 0.7)

        # At least 2 past dates and 1 future date
        if split_index >= 2 and split_index < len(dates):
            eligible_patients += 1

    prediction_results.append({
        "PARAMETER": parameter,
        "TOTAL_PATIENTS": total_patients,
        "ELIGIBLE_PATIENTS": eligible_patients,
        "NOT_ELIGIBLE": total_patients - eligible_patients
    })

prediction_report = pd.DataFrame(prediction_results)

print(prediction_report.to_string(index=False))

prediction_report.to_csv(
    os.path.join(
        OUTPUT_FOLDER,
        "prediction_feasibility_report.csv"
    ),
    index=False
)

print("\nReport saved successfully!")
from sklearn.model_selection import GroupShuffleSplit
from sklearn.pipeline import make_pipeline
from sklearn.preprocessing import StandardScaler
from sklearn.linear_model import LinearRegression
from sklearn.ensemble import RandomForestRegressor
from sklearn.metrics import mean_absolute_error, mean_squared_error, r2_score
import numpy as np

print("\n===== HEALTH TWIN ML PREDICTION EXPERIMENT =====")

ml_results = []

for parameter in selected_parameters:

    data = selected_data[
        selected_data["DESCRIPTION"] == parameter
    ].copy()

    data["DATE"] = pd.to_datetime(data["DATE"], errors="coerce")
    data["VALUE"] = pd.to_numeric(data["VALUE"], errors="coerce")

    data = data.dropna(subset=["PATIENT", "DATE", "VALUE"])

    # One reading per patient per date
    data = (
        data.groupby(["PATIENT", "DATE"])["VALUE"]
        .mean()
        .reset_index()
        .sort_values(["PATIENT", "DATE"])
    )

    rows = []

    for patient, group in data.groupby("PATIENT"):

        group = group.sort_values("DATE").reset_index(drop=True)

        for i in range(2, len(group)):

            rows.append({
                "PATIENT": patient,
                "PREVIOUS_VALUE": group.loc[i-1, "VALUE"],
                "PREVIOUS_2_VALUE": group.loc[i-2, "VALUE"],
                "DAYS_SINCE_LAST": (
                    group.loc[i, "DATE"] - group.loc[i-1, "DATE"]
                ).days,
                "DAYS_BETWEEN_PREVIOUS": (
                    group.loc[i-1, "DATE"] - group.loc[i-2, "DATE"]
                ).days,
                "TARGET": group.loc[i, "VALUE"]
            })

    feature_data = pd.DataFrame(rows)

    if len(feature_data) < 10 or feature_data["PATIENT"].nunique() < 2:
        print(f"\nSkipping {parameter}: insufficient prediction samples")
        continue

    X = feature_data[
        [
            "PREVIOUS_VALUE",
            "PREVIOUS_2_VALUE",
            "DAYS_SINCE_LAST",
            "DAYS_BETWEEN_PREVIOUS"
        ]
    ]

    y = feature_data["TARGET"]
    groups = feature_data["PATIENT"]

    splitter = GroupShuffleSplit(
        n_splits=1,
        test_size=0.2,
        random_state=42
    )

    train_index, test_index = next(
        splitter.split(X, y, groups)
    )

    X_train, X_test = X.iloc[train_index], X.iloc[test_index]
    y_train, y_test = y.iloc[train_index], y.iloc[test_index]

    models = {
        "Linear Regression": make_pipeline(
            StandardScaler(),
            LinearRegression()
        ),
        "Random Forest": RandomForestRegressor(
            n_estimators=100,
            random_state=42
        )
    }

    for model_name, model in models.items():

        model.fit(X_train, y_train)
        predictions = model.predict(X_test)

        ml_results.append({
            "PARAMETER": parameter,
            "MODEL": model_name,
            "TRAIN_SAMPLES": len(X_train),
            "TEST_SAMPLES": len(X_test),
            "MAE": mean_absolute_error(y_test, predictions),
            "RMSE": np.sqrt(mean_squared_error(y_test, predictions)),
            "R2_SCORE": r2_score(y_test, predictions)
        })

        print(
            f"{parameter} | {model_name} | "
            f"MAE: {ml_results[-1]['MAE']:.4f} | "
            f"RMSE: {ml_results[-1]['RMSE']:.4f} | "
            f"R2: {ml_results[-1]['R2_SCORE']:.4f}"
        )

ml_report = pd.DataFrame(ml_results)

ml_report.to_csv(
    os.path.join(OUTPUT_FOLDER, "ml_prediction_results.csv"),
    index=False
)

print("\n===== FINAL MODEL COMPARISON =====")
print(ml_report.to_string(index=False))
print("\nResults saved in Outputs/ml_prediction_results.csv")
print("\n===== PERSISTENCE BASELINE COMPARISON =====")

baseline_results = []

for parameter in selected_parameters:

    data = selected_data[
        selected_data["DESCRIPTION"] == parameter
    ].copy()

    data["DATE"] = pd.to_datetime(data["DATE"], errors="coerce")
    data["VALUE"] = pd.to_numeric(data["VALUE"], errors="coerce")
    data = data.dropna(subset=["PATIENT", "DATE", "VALUE"])

    data = (
        data.groupby(["PATIENT", "DATE"])["VALUE"]
        .mean()
        .reset_index()
        .sort_values(["PATIENT", "DATE"])
    )

    rows = []

    for patient, group in data.groupby("PATIENT"):

        group = group.sort_values("DATE").reset_index(drop=True)

        for i in range(2, len(group)):
            rows.append({
                "PATIENT": patient,
                "PREVIOUS_VALUE": group.loc[i-1, "VALUE"],
                "TARGET": group.loc[i, "VALUE"]
            })

    feature_data = pd.DataFrame(rows)

    if len(feature_data) < 10:
        continue

    X = feature_data[["PREVIOUS_VALUE"]]
    y = feature_data["TARGET"]
    groups = feature_data["PATIENT"]

    splitter = GroupShuffleSplit(
        n_splits=1,
        test_size=0.2,
        random_state=42
    )

    train_index, test_index = next(
        splitter.split(X, y, groups)
    )

    actual = y.iloc[test_index]
    predictions = X.iloc[test_index]["PREVIOUS_VALUE"]

    baseline_results.append({
        "PARAMETER": parameter,
        "MODEL": "Persistence Baseline",
        "MAE": mean_absolute_error(actual, predictions),
        "RMSE": np.sqrt(mean_squared_error(actual, predictions)),
        "R2_SCORE": r2_score(actual, predictions)
    })

baseline_report = pd.DataFrame(baseline_results)

print(baseline_report.to_string(index=False))

baseline_report.to_csv(
    os.path.join(OUTPUT_FOLDER, "persistence_baseline_results.csv"),
    index=False
)

print("\nPersistence baseline results saved!")

print("\n===== CROSS-PARAMETER PREDICTION DATA CHECK =====")

cross_parameters = [
    "Glucose",
    "Hemoglobin A1c/Hemoglobin.total in Blood",
    "Body Mass Index",
    "Systolic Blood Pressure",
    "Diastolic Blood Pressure",
    "Heart rate",
    "Creatinine",
    "Total Cholesterol"
]

cross_data = selected_data[
    selected_data["DESCRIPTION"].isin(cross_parameters)
].copy()

cross_data["DATE"] = pd.to_datetime(
    cross_data["DATE"], errors="coerce"
)

cross_data["VALUE"] = pd.to_numeric(
    cross_data["VALUE"], errors="coerce"
)

cross_data = cross_data.dropna(
    subset=["PATIENT", "DATE", "VALUE"]
)

# One value per patient, date and parameter
cross_data = (
    cross_data.groupby(
        ["PATIENT", "DATE", "DESCRIPTION"]
    )["VALUE"]
    .mean()
    .reset_index()
)

cross_wide = cross_data.pivot_table(
    index=["PATIENT", "DATE"],
    columns="DESCRIPTION",
    values="VALUE"
).reset_index()

print("Total patient-date records:", len(cross_wide))
print("Unique patients:", cross_wide["PATIENT"].nunique())

print("\nParameter availability:")
print(cross_wide[cross_parameters].notna().sum())

print("\nCombined data sample:")
print(cross_wide.head())

cross_wide.to_csv(
    os.path.join(
        OUTPUT_FOLDER,
        "cross_parameter_data_check.csv"
    ),
    index=False
)

print("\nCross-parameter data check saved!")

# ==========================================================
# STAGE 1: HISTORICAL CROSS-PARAMETER ALIGNMENT
# ==========================================================

print("\n===== HISTORICAL CROSS-PARAMETER ALIGNMENT =====")

import pandas as pd

# 1. Prepare selected observation data
alignment_data = selected_data.copy()

alignment_data["DATE"] = pd.to_datetime(
    alignment_data["DATE"], errors="coerce", utc=True
)

alignment_data["VALUE"] = pd.to_numeric(
    alignment_data["VALUE"], errors="coerce"
)

alignment_data = alignment_data.dropna(
    subset=["PATIENT", "DATE", "DESCRIPTION", "VALUE"]
)

# 2. Combine multiple readings of the same parameter
#    recorded for the same patient on the same date
alignment_data = (
    alignment_data
    .groupby(
        ["PATIENT", "DATE", "DESCRIPTION"],
        as_index=False
    )["VALUE"]
    .mean()
)

# 3. Select Glucose as the initial prediction target
glucose_names = [
    name for name in alignment_data["DESCRIPTION"].unique()
    if "glucose" in str(name).lower()
]

if not glucose_names:
    raise ValueError("Glucose parameter not found in selected_data.")

target_name = glucose_names[0]

target_data = alignment_data[
    alignment_data["DESCRIPTION"] == target_name
][["PATIENT", "DATE", "VALUE"]].copy()

target_data = target_data.rename(
    columns={"VALUE": "TARGET_GLUCOSE"}
)

target_data = target_data.sort_values("DATE").reset_index(drop=True)

# 4. Align every selected parameter using only
#    observations strictly earlier than target date

aligned_data = target_data.copy()

parameter_names = sorted(
    alignment_data["DESCRIPTION"].unique()
)

for parameter in parameter_names:

    history = alignment_data[
        alignment_data["DESCRIPTION"] == parameter
    ][["PATIENT", "DATE", "VALUE"]].copy()

    history = history.rename(
        columns={
            "DATE": "HISTORY_DATE",
            "VALUE": "VALUE"
        }
    )

    # merge_asof needs the time key sorted
    left = aligned_data.sort_values("DATE").copy()
    right = history.sort_values("HISTORY_DATE").copy()

    left = pd.merge_asof(
        left,
        right,
        left_on="DATE",
        right_on="HISTORY_DATE",
        by="PATIENT",
        direction="backward",
        allow_exact_matches=False
    )

    feature_name = f"PREVIOUS_{parameter}"

    left = left.rename(columns={"VALUE": feature_name})

    # Calculate how old the historical observation is
    age_name = f"AGE_DAYS_{parameter}"

    left[age_name] = (
        left["DATE"] - left["HISTORY_DATE"]
    ).dt.total_seconds() / 86400

    # Missingness indicator: 1 means no earlier value found
    left[f"MISSING_{parameter}"] = (
        left[feature_name].isna().astype(int)
    )

    left = left.drop(columns=["HISTORY_DATE"])

    aligned_data = left

# 5. Save the aligned dataset
output_file = (
    f"{OUTPUT_FOLDER}/historical_cross_parameter_alignment.csv"
)

aligned_data.to_csv(output_file, index=False)

# 6. Display summary
print("Target parameter:", target_name)
print("Total target records:", len(aligned_data))
print("Unique patients:", aligned_data["PATIENT"].nunique())

print("\n===== PARAMETER ALIGNMENT SUMMARY =====")

for parameter in parameter_names:

    feature_name = f"PREVIOUS_{parameter}"

    available = aligned_data[feature_name].notna().sum()

    missing = aligned_data[feature_name].isna().sum()

    print(
        f"{parameter}: "
        f"Available={available}, Missing={missing}"
    )

print("\nOutput saved:", output_file)

print("\n===== SAMPLE ALIGNED RECORDS =====")
print(aligned_data.head(10).to_string(index=False))

# ==========================================================
# STAGE 1: MODEL A vs MODEL B
# Single-parameter vs Multi-parameter prediction
# ==========================================================

print("\n===== MODEL A vs MODEL B EXPERIMENT =====")

import os
import numpy as np
import pandas as pd

from sklearn.model_selection import GroupShuffleSplit
from sklearn.impute import SimpleImputer
from sklearn.pipeline import Pipeline
from sklearn.preprocessing import StandardScaler
from sklearn.linear_model import LinearRegression
from sklearn.ensemble import RandomForestRegressor
from sklearn.metrics import mean_absolute_error, mean_squared_error, r2_score

# 1. Prepare data in patient-wise chronological order
experiment_data = aligned_data.copy()

experiment_data = experiment_data.sort_values(
    ["PATIENT", "DATE"]
).reset_index(drop=True)

# Previous two glucose readings
experiment_data["PREVIOUS2_Glucose"] = (
    experiment_data.groupby("PATIENT")["TARGET_GLUCOSE"].shift(2)
)

# Previous glucose reading interval
experiment_data["GLUCOSE_GAP_DAYS"] = (
    experiment_data["AGE_DAYS_Glucose"]
)

# 2. Model A features: only previous glucose history
model_a_features = [
    "PREVIOUS_Glucose",
    "PREVIOUS2_Glucose",
    "GLUCOSE_GAP_DAYS"
]

# 3. Model B features: glucose history + other parameters
model_b_features = model_a_features.copy()

for parameter in parameter_names:

    if parameter == target_name:
        continue

    model_b_features.extend([
        f"PREVIOUS_{parameter}",
        f"AGE_DAYS_{parameter}",
        f"MISSING_{parameter}"
    ])

# 4. Use the same eligible target records for both models
experiment_data = experiment_data.dropna(
    subset=[
        "TARGET_GLUCOSE",
        "PREVIOUS_Glucose",
        "PREVIOUS2_Glucose",
        "GLUCOSE_GAP_DAYS"
    ]
).copy()

X_a = experiment_data[model_a_features].copy()
X_b = experiment_data[model_b_features].copy()

y = experiment_data["TARGET_GLUCOSE"].copy()
groups = experiment_data["PATIENT"].copy()

print("Eligible target records:", len(experiment_data))
print("Unique patients:", groups.nunique())
print("Model A feature count:", len(model_a_features))
print("Model B feature count:", len(model_b_features))

# 5. Patient-wise train/test split
splitter = GroupShuffleSplit(
    n_splits=1,
    test_size=0.20,
    random_state=42
)

train_idx, test_idx = next(
    splitter.split(X_a, y, groups=groups)
)

X_a_train = X_a.iloc[train_idx]
X_a_test = X_a.iloc[test_idx]

X_b_train = X_b.iloc[train_idx]
X_b_test = X_b.iloc[test_idx]

y_train = y.iloc[train_idx]
y_test = y.iloc[test_idx]

print("\nTraining records:", len(train_idx))
print("Testing records:", len(test_idx))
print("Training patients:", groups.iloc[train_idx].nunique())
print("Testing patients:", groups.iloc[test_idx].nunique())

# 6. Evaluation helper
results = []

def evaluate_model(name, model, X_train, X_test):

    model.fit(X_train, y_train)

    predictions = model.predict(X_test)

    mae = mean_absolute_error(y_test, predictions)
    rmse = np.sqrt(mean_squared_error(y_test, predictions))
    r2 = r2_score(y_test, predictions)

    results.append({
        "MODEL": name,
        "MAE": mae,
        "RMSE": rmse,
        "R2": r2
    })

    print(
        f"{name}: MAE={mae:.4f}, "
        f"RMSE={rmse:.4f}, R2={r2:.4f}"
    )

# 7. Persistence baseline
persistence_predictions = X_a_test["PREVIOUS_Glucose"]

results.append({
    "MODEL": "Persistence Baseline",
    "MAE": mean_absolute_error(y_test, persistence_predictions),
    "RMSE": np.sqrt(
        mean_squared_error(y_test, persistence_predictions)
    ),
    "R2": r2_score(y_test, persistence_predictions)
})

# 8. Model A – Linear Regression
model_a_lr = Pipeline([
    ("imputer", SimpleImputer(strategy="median")),
    ("scaler", StandardScaler()),
    ("model", LinearRegression())
])

evaluate_model(
    "Model A - Linear Regression",
    model_a_lr,
    X_a_train,
    X_a_test
)

# 9. Model B – Linear Regression
model_b_lr = Pipeline([
    ("imputer", SimpleImputer(strategy="median")),
    ("scaler", StandardScaler()),
    ("model", LinearRegression())
])

evaluate_model(
    "Model B - Linear Regression",
    model_b_lr,
    X_b_train,
    X_b_test
)

# 10. Model A – Random Forest
model_a_rf = Pipeline([
    ("imputer", SimpleImputer(strategy="median")),
    ("model", RandomForestRegressor(
        n_estimators=100,
        random_state=42,
        n_jobs=-1
    ))
])

evaluate_model(
    "Model A - Random Forest",
    model_a_rf,
    X_a_train,
    X_a_test
)

# 11. Model B – Random Forest
model_b_rf = Pipeline([
    ("imputer", SimpleImputer(strategy="median")),
    ("model", RandomForestRegressor(
        n_estimators=100,
        random_state=42,
        n_jobs=-1
    ))
])

evaluate_model(
    "Model B - Random Forest",
    model_b_rf,
    X_b_train,
    X_b_test
)

# 12. Save results
results_df = pd.DataFrame(results)

results_df = results_df[
    ["MODEL", "MAE", "RMSE", "R2"]
]

output_path = os.path.join(
    OUTPUT_FOLDER,
    "model_a_vs_model_b_results.csv"
)

results_df.to_csv(output_path, index=False)

print("\n===== FINAL MODEL COMPARISON =====")
print(results_df.to_string(index=False))

print("\nResults saved:", output_path)
# ==========================================
# MODEL A vs MODEL B - RESULT VISUALIZATION
# ==========================================

import matplotlib.pyplot as plt

results_path = os.path.join(
    OUTPUT_FOLDER,
    "model_a_vs_model_b_results.csv"
)

results_df = pd.read_csv(results_path)

metrics = ["MAE", "RMSE", "R2"]

for metric in metrics:

    plt.figure(figsize=(10, 6))

    plt.bar(
        results_df["MODEL"],
        results_df[metric]
    )

    plt.title(f"Model A vs Model B - {metric} Comparison")
    plt.xlabel("Models")
    plt.ylabel(metric)
    plt.xticks(rotation=25, ha="right")
    plt.tight_layout()

    graph_path = os.path.join(
        OUTPUT_FOLDER,
        f"model_comparison_{metric}.png"
    )

    plt.savefig(graph_path, dpi=300)
    plt.close()

    print("Graph saved:", graph_path)

print("\nAll model comparison graphs generated successfully!")
# ==========================================
# STAGE 2 - FEATURE ENGINEERING
# ==========================================

# Sort patient records chronologically
engineered_data = aligned_data.sort_values(
    ["PATIENT", "DATE"]
).copy()

# Third previous glucose reading
engineered_data["PREVIOUS3_Glucose"] = (
    engineered_data.groupby("PATIENT")["TARGET_GLUCOSE"]
    .shift(3)
)

# Average of previous 3 glucose readings
engineered_data["GLUCOSE_ROLLING_MEAN"] = (
    engineered_data.groupby("PATIENT")["TARGET_GLUCOSE"]
    .transform(
        lambda s: s.shift(1).rolling(3, min_periods=2).mean()
    )
)

# Standard deviation of previous 3 glucose readings
engineered_data["GLUCOSE_ROLLING_STD"] = (
    engineered_data.groupby("PATIENT")["TARGET_GLUCOSE"]
    .transform(
        lambda s: s.shift(1).rolling(3, min_periods=2).std()
    )
)

# Change between previous and second previous readings
# Create second previous glucose reading
engineered_data["PREVIOUS2_Glucose"] = (
    engineered_data.groupby("PATIENT")["TARGET_GLUCOSE"]
    .shift(2)
)

# Calculate glucose change
engineered_data["GLUCOSE_CHANGE"] = (
    engineered_data["PREVIOUS_Glucose"]
    - engineered_data["PREVIOUS2_Glucose"]
)

# Save engineered dataset
feature_path = os.path.join(
    OUTPUT_FOLDER,
    "glucose_engineered_features.csv"
)

engineered_data.to_csv(feature_path, index=False)

print("\n===== FEATURE ENGINEERING RESULTS =====")

new_features = [
    "PREVIOUS3_Glucose",
    "GLUCOSE_ROLLING_MEAN",
    "GLUCOSE_ROLLING_STD",
    "GLUCOSE_CHANGE"
]

print("New features created:", len(new_features))

for feature in new_features:
    print(
        feature,
        "| Available:",
        engineered_data[feature].notna().sum(),
        "| Missing:",
        engineered_data[feature].isna().sum()
    )

print("\nTotal records:", len(engineered_data))
print("Saved:", feature_path)
# ==========================================
# STAGE 2 - FEATURE IMPROVEMENT EXPERIMENT
# MODEL B vs MODEL C
# ==========================================

from sklearn.impute import SimpleImputer
from sklearn.pipeline import Pipeline
from sklearn.preprocessing import StandardScaler
from sklearn.linear_model import LinearRegression
from sklearn.ensemble import RandomForestRegressor
from sklearn.metrics import mean_absolute_error, mean_squared_error, r2_score
from sklearn.model_selection import GroupShuffleSplit

# Model B features
model_b_features = model_b_features if "model_b_features" in globals() else None

# Recreate Model B features with correct column names
model_b_features = [
    "PREVIOUS_Glucose",
    "PREVIOUS2_Glucose",
    "AGE_DAYS_Glucose"
]

for parameter in parameter_names:
    if parameter != target_name:
        model_b_features.extend([
            f"PREVIOUS_{parameter}",
            f"AGE_DAYS_{parameter}",
            f"MISSING_{parameter}"
        ])

# Model C adds engineered features
model_c_features = model_b_features + [
    "PREVIOUS3_Glucose",
    "GLUCOSE_ROLLING_MEAN",
    "GLUCOSE_ROLLING_STD",
    "GLUCOSE_CHANGE"
]

# Check feature names before training
print("\n===== FEATURE COLUMN CHECK =====")
print("Model B:", model_b_features)
print("Model C:", model_c_features)

missing_columns = [
    col for col in model_c_features
    if col not in engineered_data.columns
]

print("Missing columns:", missing_columns)

if missing_columns:
    raise ValueError("Some required feature columns are missing!")
model_c_features = model_b_features + new_features

# Keep same eligible records for both models
experiment_data = engineered_data.dropna(
    subset=[
        "TARGET_GLUCOSE",
        "PREVIOUS_Glucose",
        "PREVIOUS2_Glucose",
        "AGE_DAYS_Glucose"
    ]
).copy()

# Patient-wise split
splitter = GroupShuffleSplit(
    n_splits=1,
    test_size=0.20,
    random_state=42
)

train_idx, test_idx = next(
    splitter.split(
        experiment_data,
        groups=experiment_data["PATIENT"]
    )
)

train_data = experiment_data.iloc[train_idx]
test_data = experiment_data.iloc[test_idx]

y_train = train_data["TARGET_GLUCOSE"]
y_test = test_data["TARGET_GLUCOSE"]

results = []

models = {
    "Linear Regression": LinearRegression(),
    "Random Forest": RandomForestRegressor(
        n_estimators=100,
        random_state=42,
        n_jobs=-1
    )
}

for model_name, model in models.items():

    for version, features in [
        ("Model B", model_b_features),
        ("Model C", model_c_features)
    ]:

        pipeline = Pipeline([
            ("imputer", SimpleImputer(strategy="median")),
            ("scaler", StandardScaler()),
            ("model", model)
        ])

        pipeline.fit(train_data[features], y_train)

        predictions = pipeline.predict(test_data[features])

        mae = mean_absolute_error(y_test, predictions)
        rmse = mean_squared_error(y_test, predictions) ** 0.5
        r2 = r2_score(y_test, predictions)

        results.append({
            "MODEL": f"{version} - {model_name}",
            "MAE": mae,
            "RMSE": rmse,
            "R2": r2
        })

        print(
            f"{version} - {model_name}: "
            f"MAE={mae:.4f}, RMSE={rmse:.4f}, R2={r2:.4f}"
        )

results_df = pd.DataFrame(results)

print("\n===== MODEL B vs MODEL C COMPARISON =====")
print(results_df.to_string(index=False))

results_df.to_csv(
    os.path.join(
        OUTPUT_FOLDER,
        "model_b_vs_model_c_results.csv"
    ),
    index=False
)

print("\nResults saved successfully!")
print("\nMissing feature columns:")

for feature in features:
    if feature not in train_data.columns:
        print("NOT FOUND:", feature)

print("\nAvailable columns:")
print(train_data.columns.tolist())
# ==========================================
# STAGE 2 - RANDOM FOREST HYPERPARAMETER TUNING
# ==========================================

from sklearn.model_selection import GridSearchCV, GroupKFold
from sklearn.pipeline import Pipeline
from sklearn.impute import SimpleImputer
from sklearn.ensemble import RandomForestRegressor
from sklearn.metrics import mean_absolute_error, mean_squared_error, r2_score

print("\n===== RANDOM FOREST HYPERPARAMETER TUNING =====")

# Pipeline
rf_pipeline = Pipeline([
    ("imputer", SimpleImputer(strategy="median")),
    ("model", RandomForestRegressor(
        random_state=42,
        n_jobs=-1
    ))
])

# Parameters to test
param_grid = {
    "model__n_estimators": [100, 200],
    "model__max_depth": [None, 10, 20],
    "model__min_samples_split": [2, 5],
    "model__min_samples_leaf": [1, 2]
}

# Patient-wise cross-validation
group_cv = GroupKFold(n_splits=3)

grid_search = GridSearchCV(
    estimator=rf_pipeline,
    param_grid=param_grid,
    scoring="neg_mean_absolute_error",
    cv=group_cv,
    n_jobs=-1,
    verbose=1
)

# Tune only on training data
grid_search.fit(
    train_data[model_c_features],
    y_train,
    groups=train_data["PATIENT"]
)

# Best model
best_model = grid_search.best_estimator_

print("\nBest Parameters:")
print(grid_search.best_params_)

print("\nBest Cross-Validation MAE:")
print(-grid_search.best_score_)

# Evaluate on untouched test data
tuned_predictions = best_model.predict(
    test_data[model_c_features]
)

tuned_mae = mean_absolute_error(y_test, tuned_predictions)
tuned_rmse = mean_squared_error(y_test, tuned_predictions) ** 0.5
tuned_r2 = r2_score(y_test, tuned_predictions)

print("\n===== TUNED MODEL TEST RESULTS =====")
print(f"MAE:  {tuned_mae:.4f}")
print(f"RMSE: {tuned_rmse:.4f}")
print(f"R2:   {tuned_r2:.4f}")

# Save results
tuning_results = pd.DataFrame([{
    "MODEL": "Tuned Model C - Random Forest",
    "BEST_PARAMETERS": str(grid_search.best_params_),
    "CV_MAE": -grid_search.best_score_,
    "TEST_MAE": tuned_mae,
    "TEST_RMSE": tuned_rmse,
    "TEST_R2": tuned_r2
}])

tuning_results.to_csv(
    os.path.join(
        OUTPUT_FOLDER,
        "random_forest_tuning_results.csv"
    ),
    index=False
)

print("\nTuning results saved successfully!")
# ==========================================
# STAGE 2 - WEAK PARAMETER IMPROVEMENT
# HEART RATE AND CREATININE
# ==========================================

from sklearn.model_selection import GroupShuffleSplit
from sklearn.pipeline import Pipeline
from sklearn.impute import SimpleImputer
from sklearn.ensemble import RandomForestRegressor
from sklearn.metrics import mean_absolute_error, mean_squared_error, r2_score

weak_results = []

for parameter in ["Heart rate", "Creatinine"]:

    print(f"\n===== {parameter} IMPROVEMENT EXPERIMENT =====")

    # Select parameter records
    param_data = selected_data[
        selected_data["DESCRIPTION"] == parameter
    ].copy()

    param_data["DATE"] = pd.to_datetime(
        param_data["DATE"], utc=True
    )

    param_data["VALUE"] = pd.to_numeric(
        param_data["VALUE"], errors="coerce"
    )

    param_data = param_data.dropna(
        subset=["PATIENT", "DATE", "VALUE"]
    )

    # Combine same-day readings
    param_data = (
        param_data.groupby(["PATIENT", "DATE"], as_index=False)
        ["VALUE"].mean()
    )

    param_data = param_data.sort_values(
        ["PATIENT", "DATE"]
    ).copy()

    grouped = param_data.groupby("PATIENT")

    # Historical features
    param_data["PREVIOUS1"] = grouped["VALUE"].shift(1)
    param_data["PREVIOUS2"] = grouped["VALUE"].shift(2)
    param_data["PREVIOUS3"] = grouped["VALUE"].shift(3)

    param_data["PREVIOUS_DATE"] = grouped["DATE"].shift(1)

    param_data["GAP_DAYS"] = (
        param_data["DATE"] - param_data["PREVIOUS_DATE"]
    ).dt.total_seconds() / 86400

    param_data["ROLLING_MEAN"] = (
        param_data.groupby("PATIENT")["VALUE"]
        .transform(
            lambda s: s.shift(1).rolling(3, min_periods=2).mean()
        )
    )

    param_data["ROLLING_STD"] = (
        param_data.groupby("PATIENT")["VALUE"]
        .transform(
            lambda s: s.shift(1).rolling(3, min_periods=2).std()
        )
    )

    param_data["VALUE_CHANGE"] = (
        param_data["PREVIOUS1"] - param_data["PREVIOUS2"]
    )

    baseline_features = [
        "PREVIOUS1",
        "PREVIOUS2",
        "GAP_DAYS"
    ]

    improved_features = baseline_features + [
        "PREVIOUS3",
        "ROLLING_MEAN",
        "ROLLING_STD",
        "VALUE_CHANGE"
    ]

    # Same eligible records for both models
    eligible = param_data.dropna(
        subset=baseline_features + ["VALUE"]
    ).copy()

    print("Eligible records:", len(eligible))
    print("Unique patients:", eligible["PATIENT"].nunique())

    if eligible["PATIENT"].nunique() < 5:
        print("Not enough patients for reliable patient-wise split.")
        continue

    # Patient-wise train/test split
    splitter = GroupShuffleSplit(
        n_splits=1,
        test_size=0.20,
        random_state=42
    )

    train_idx, test_idx = next(
        splitter.split(
            eligible,
            groups=eligible["PATIENT"]
        )
    )

    train_data = eligible.iloc[train_idx]
    test_data = eligible.iloc[test_idx]

    y_train = train_data["VALUE"]
    y_test = test_data["VALUE"]

    # Same tuned Random Forest settings
    for version, features in [
        ("Baseline Features", baseline_features),
        ("Improved Features", improved_features)
    ]:

        model = Pipeline([
            ("imputer", SimpleImputer(strategy="median")),
            ("regressor", RandomForestRegressor(
                n_estimators=200,
                max_depth=10,
                min_samples_split=5,
                min_samples_leaf=1,
                random_state=42,
                n_jobs=-1
            ))
        ])

        model.fit(train_data[features], y_train)

        predictions = model.predict(test_data[features])

        mae = mean_absolute_error(y_test, predictions)
        rmse = mean_squared_error(y_test, predictions) ** 0.5
        r2 = r2_score(y_test, predictions)

        weak_results.append({
            "PARAMETER": parameter,
            "MODEL": version,
            "MAE": mae,
            "RMSE": rmse,
            "R2": r2
        })

        print(
            f"{version}: MAE={mae:.4f}, "
            f"RMSE={rmse:.4f}, R2={r2:.4f}"
        )

# Save comparison
weak_results_df = pd.DataFrame(weak_results)

print("\n===== WEAK PARAMETER COMPARISON =====")
print(weak_results_df.to_string(index=False))

weak_results_df.to_csv(
    os.path.join(
        OUTPUT_FOLDER,
        "weak_parameter_improvement_results.csv"
    ),
    index=False
)

print("\nWeak parameter results saved successfully!")
# ==========================================
# STAGE 3 - PATIENT-WISE VALIDATION CHECK
# ==========================================

print("\n===== PATIENT-WISE VALIDATION CHECK =====")

# Model B vs Model C experiment split
train_patients = set(train_data["PATIENT"].unique())
test_patients = set(test_data["PATIENT"].unique())

overlap = train_patients.intersection(test_patients)

print("Training patients:", len(train_patients))
print("Testing patients:", len(test_patients))
print("Overlapping patients:", len(overlap))

if len(overlap) == 0:
    print("RESULT: PASS - No patient overlap detected.")
else:
    print("RESULT: FAIL - Patient overlap detected!")

# Verify record counts
print("\nTraining records:", len(train_data))
print("Testing records:", len(test_data))

# Save validation report
validation_report = pd.DataFrame([{
    "TRAINING_PATIENTS": len(train_patients),
    "TESTING_PATIENTS": len(test_patients),
    "OVERLAPPING_PATIENTS": len(overlap),
    "VALIDATION_STATUS": (
        "PASS" if len(overlap) == 0 else "FAIL"
    )
}])

validation_report.to_csv(
    os.path.join(
        OUTPUT_FOLDER,
        "patient_wise_validation_report.csv"
    ),
    index=False
)

print("\nPatient-wise validation report saved!")
# ==========================================
# STAGE 3 - CHRONOLOGICAL VALIDATION
# ==========================================

from sklearn.impute import SimpleImputer
from sklearn.pipeline import Pipeline
from sklearn.ensemble import RandomForestRegressor
from sklearn.metrics import mean_absolute_error, mean_squared_error, r2_score
import numpy as np

print("\n===== CHRONOLOGICAL VALIDATION =====")

# Create a separate dataset
chrono_data = engineered_data.copy()

chrono_data["DATE"] = pd.to_datetime(chrono_data["DATE"])

# Keep records with a valid target and patient ID
print("\nChrono data columns:")
print(chrono_data.columns.tolist())

print("\nChrono data preview:")
print(chrono_data.head())
chrono_data = chrono_data.dropna(
    subset=["PATIENT", "DATE", "TARGET_GLUCOSE"]
)

# Sort each patient's records chronologically
chrono_data = chrono_data.sort_values(
    ["PATIENT", "DATE"]
)

# Split each patient:
# Earlier 80% -> Training
# Later 20% -> Testing

chrono_train_parts = []
chrono_test_parts = []

for patient, group in chrono_data.groupby("PATIENT"):

    group = group.sort_values("DATE")

    if len(group) < 2:
        continue

    split_index = int(len(group) * 0.8)
    split_index = max(1, min(split_index, len(group) - 1))

    chrono_train_parts.append(group.iloc[:split_index])
    chrono_test_parts.append(group.iloc[split_index:])

chrono_train = pd.concat(chrono_train_parts)
chrono_test = pd.concat(chrono_test_parts)

# Select Model C features
X_train_chrono = chrono_train[model_c_features]
X_test_chrono = chrono_test[model_c_features]

y_train_chrono = chrono_train[target_name]
y_train_chrono = chrono_train["TARGET_GLUCOSE"]

# Model pipeline
chrono_model = Pipeline([
    ("imputer", SimpleImputer(strategy="median")),
    ("model", RandomForestRegressor(
        n_estimators=200,
        max_depth=10,
        min_samples_split=5,
        min_samples_leaf=1,
        random_state=42,
        n_jobs=-1
    ))
])

# Train and predict
chrono_model.fit(X_train_chrono, y_train_chrono)

chrono_predictions = chrono_model.predict(X_test_chrono)

# Evaluation
chrono_mae = mean_absolute_error(
    y_test_chrono, chrono_predictions
)

chrono_rmse = np.sqrt(
    mean_squared_error(y_test_chrono, chrono_predictions)
)

chrono_r2 = r2_score(
    y_test_chrono, chrono_predictions
)

print("\nTraining records:", len(chrono_train))
print("Testing records:", len(chrono_test))

print(
    "Training patients:",
    chrono_train["PATIENT"].nunique()
)

print(
    "Testing patients:",
    chrono_test["PATIENT"].nunique()
)

print("\n===== CHRONOLOGICAL MODEL RESULTS =====")
print("MAE:", round(chrono_mae, 4))
print("RMSE:", round(chrono_rmse, 4))
print("R2:", round(chrono_r2, 4))

# Verify date separation for every patient
date_overlap = 0

for patient in chrono_train["PATIENT"].unique():

    train_dates = chrono_train.loc[
        chrono_train["PATIENT"] == patient, "DATE"
    ]

    test_dates = chrono_test.loc[
        chrono_test["PATIENT"] == patient, "DATE"
    ]

    if len(test_dates) > 0:
        if train_dates.max() >= test_dates.min():
            date_overlap += 1

print("\nPatients with chronological order violations:", date_overlap)

# Save results
chrono_results = pd.DataFrame([{
    "TRAINING_RECORDS": len(chrono_train),
    "TESTING_RECORDS": len(chrono_test),
    "TRAINING_PATIENTS": chrono_train["PATIENT"].nunique(),
    "TESTING_PATIENTS": chrono_test["PATIENT"].nunique(),
    "MAE": chrono_mae,
    "RMSE": chrono_rmse,
    "R2": chrono_r2,
    "DATE_ORDER_VIOLATIONS": date_overlap
}])

chrono_results.to_csv(
    os.path.join(
        OUTPUT_FOLDER,
        "chronological_validation_results.csv"
    ),
    index=False
)

print("\nChronological validation results saved!")

