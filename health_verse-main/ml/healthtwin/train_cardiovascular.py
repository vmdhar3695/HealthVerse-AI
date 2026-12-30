"""Train calibrated longitudinal Cardiovascular Composite & Hyperlipidemia risk models."""

from __future__ import annotations

import json
from ml.healthtwin.calibration import train_and_calibrate_targets


def main() -> dict:
    report = train_and_calibrate_targets(["hyperlipidemia", "cvd_composite"])
    print(json.dumps({k: report[k] for k in ["hyperlipidemia", "cvd_composite"]}, indent=2))
    return report


if __name__ == "__main__":
    main()
