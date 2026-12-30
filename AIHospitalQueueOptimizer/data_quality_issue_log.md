
# M1.3 – AI Hospital Queue Optimizer
## Data Quality Issue Log

**Dataset:** Synthetic Dataset of Emergency Healthcare Services  
**Author:** Marco Ferreira  
**Year:** 2024  
**Source:** Zenodo  
**DOI:** https://doi.org/10.5281/zenodo.14031713  
**License:** CC BY 4.0

---

## 1. Dataset Overview

The dataset contains 9 CSV files representing different stages of emergency healthcare services.

| Dataset | Actual Records | Columns |
|---|---:|---:|
| CheckBloodPressure | 112 | 8 |
| CheckPatientType | 242 | 8 |
| Fill_Information | 14 | 8 |
| MedicalRecord1 | 84 | 10 |
| MedicalRecord2 | 28 | 10 |
| MedicalRecord3 | 10 | 10 |
| MedicalRecord4 | 117 | 10 |
| OutPatientDepartment | 236 | 7 |
| Triage | 112 | 10 |
| **Total** | **955** | — |

Note: Total represents the sum of records across all nine CSV files, not unique patients.

## 2. Identified Data Quality Issues

### Issue 1: Inconsistent Decimal Formatting

- Several numeric fields contain multiple commas.
- Examples include Waiting Time and Utilization %.
- The intended decimal placement is not explicitly documented.
- Automatic conversion may produce incorrect values.

**Status:** Requires further verification.

### Issue 2: Utilization Percentage Encoding

- Utilization % values have inconsistent formats.
- Examples include `0,511300642594184` and `143,228,152,572,117`.
- The README describes utilization as a percentage but does not specify the original numeric encoding or calculation formula.

**Status:** Requires clarification. No conversion applied.

### Issue 3: README Record Count Mismatch

| Dataset | Actual Records | README Records |
|---|---:|---:|
| CheckPatientType | 242 | 297 |
| Triage | 112 | 293 |

Other dataset record counts match their respective README documentation.

**Status:** Discrepancies documented.

### Issue 4: Main README Missing

- JSON-LD metadata lists a `README.txt` file.
- A separate overall README was not found in the downloaded Data_Raw folder.
- Individual README files are available for all nine datasets.

**Status:** Main README not located.

### Issue 5: Column Naming Inconsistency

- Triage contains the column name `Resourse Used`.
- Some column names contain extra spaces.
- These naming inconsistencies should be reviewed before standardization.

**Status:** Identified; original files preserved.

## 3. Initial Data Quality Results

- Total CSV files: 9
- Total records: 955
- Initial missing values: 0
- Initial exact duplicate rows: 0
- Waiting-time timestamp comparisons: 719
- Outpatient department timestamp comparisons: Not available.

**Important:** Waiting-time comparisons used inferred decimal placement based on timestamp differences. These comparisons are preliminary and do not independently verify the original numeric encoding.

## 4. Data Handling Decisions

1. Original CSV files are preserved in Data_Raw.
2. No uncertain numeric values have been modified.
3. Decimal formatting issues require further investigation.
4. README count discrepancies are documented.
5. Cleaning will be performed only after validation of the affected fields.

## 5. Conclusion

The initial data quality assessment identified numeric formatting inconsistencies, utilization encoding uncertainties, README record count discrepancies, and column naming issues.

The original dataset is preserved without destructive modifications. Further validation is required before creating the final cleaned dataset.

---

**Module:** M1.3 – Hospital Operations Data  
**Project:** HealthVerse AI
