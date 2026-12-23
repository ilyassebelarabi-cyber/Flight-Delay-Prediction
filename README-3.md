# Early Flight Delay Prediction and Taxi Fuel

**Accuracy, Confidence and Explanation Across Time and Airports**

IEEE-ICCA 2026 | Paper ID: 1571391928

**Authors:** Ilyasse Belarbi, Chayma El Mellouki, Zineb Alarda, Yousra Chtouki

School of Science and Engineering, Al Akhawayn University in Ifrane, Morocco

## Overview

This research investigates whether a flight-delay prediction model trained at JFK can generalize to a later year and previously unseen airports. Predictions are made using information available two hours before scheduled departure, with a delay defined as at least 15 minutes.

We evaluate predictive performance, conformal prediction confidence, SHAP explanation stability, and the concentration of excess taxi-out engine-minutes among flights flagged as delayed.

## Dataset and notebook

- [Public dataset on Kaggle](https://www.kaggle.com/datasets/zinebalarda/flight-delays-and-taxi-times-jfk-lga-atl-phx-22-24)
- [Experimental Jupyter notebook](Flight_Delay_Project.ipynb)

The dataset contains 2,370,683 completed departures from JFK, LGA, ATL and PHX between 2022 and 2024, with 28 model input features. It combines real historical records from three public sources:

- [Bureau of Transportation Statistics](https://transtats.bts.gov/): flight schedules, delays and taxi times.
- [Iowa Environmental Mesonet](https://mesonet.agron.iastate.edu/): historical METAR weather observations.
- [FAA Aircraft Registry](https://registry.faa.gov/database/ReleasableAircraft.zip): aircraft characteristics.

Weather observations are matched to flights using reports issued two to five hours before scheduled departure. Post-departure outcomes are excluded from model inputs.

## Repository contents

| File | Description |
|---|---|
| `Flight_Delay_Project.ipynb` | Experimental analysis and model evaluation |
| `build_dataset.py` | Downloads, cleans and joins the three public data sources for the four study airports |
| `clean_bts.py` | Preliminary monthly BTS cleaning script |
| `cleaning_report.md` | Cleaning audit for January 2024 |
| `bts_2024_01_clean.csv` | Cleaned preliminary monthly records |
| `bts_2024_01_cancelled_diverted.csv` | Excluded cancelled and diverted flights from the preliminary test |

The preliminary January 2024 cleaning experiment covers 12 airports; the final research dataset covers four.

## Experimental design

| Stage | Data |
|---|---|
| Training | JFK, January 2022–June 2023 |
| Validation | JFK, July–August 2023 |
| Conformal calibration | JFK, September 2023 |
| In-time test | JFK, October–December 2023 |
| Temporal transfer | JFK, 2024 |
| Geographical transfer | LGA, ATL and PHX, 2024 |

Methods include logistic regression, XGBoost, a historical-rate baseline, split conformal prediction, SHAP, Kendall's tau, population stability index and day-level bootstrap confidence intervals.

## Main results

| Test set | XGBoost AUC | Conformal coverage | Excess taxi lift |
|---|---:|---:|---:|
| JFK Q4 2023 | 0.732 | 89.9% | 1.34 |
| JFK 2024 | 0.715 | 87.3% | 1.43 |
| LGA 2024 | 0.682 | 90.2% | 1.28 |
| ATL 2024 | 0.651 | 87.4% | 1.13 |
| PHX 2024 | 0.611 | 88.8% | 0.68 |

The model transfers better across time than across airports. Feature rankings remain relatively stable, but confident predictions become less reliable at unfamiliar airports. At PHX, XGBoost does not outperform the historical-rate baseline.

Excess taxi-out engine-minutes are an operational proxy, not measured fuel consumption or demonstrated fuel savings. Conformal coverage is not classification accuracy.

## Reproducing the experiments

1. Download the three yearly Parquet files from Kaggle.
2. Create a Google Drive folder named `flight_delay_data` under My Drive.
3. Place the three Parquet files and `clean_bts.py` in that folder. Create a `clean_out` subfolder containing the two January CSV files and `cleaning_report.md` from this repository.
4. Open `Flight_Delay_Project.ipynb` in Google Colab, grant Drive access and run all cells.

The documented dependencies include pandas, NumPy, Matplotlib, seaborn, SciPy, scikit-learn, XGBoost and SHAP. To rebuild the dataset from public sources, the scripts also require requests, pyarrow, airportsdata and tabulate.

```bash
pip install pandas numpy matplotlib seaborn scipy scikit-learn xgboost shap requests pyarrow airportsdata tabulate
python build_dataset.py
```

The FAA registry is updated over time, so rebuilding from the live sources may not reproduce the original snapshot exactly. Use the archived Kaggle dataset for comparison with the reported experiments.

## Citation

I. Belarbi, C. El Mellouki, Z. Alarda, and Y. Chtouki, “Early Flight Delay Prediction and Taxi Fuel: Accuracy, Confidence and Explanation Across Time and Airports,” IEEE-ICCA 2026, Paper ID 1571391928.

## Acknowledgments

This research was conducted at the School of Science and Engineering, Al Akhawayn University in Ifrane, with the guidance of Dr. Yousra Chtouki.
