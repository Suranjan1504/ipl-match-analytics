# Data files

The Python pipeline expects these source files:

- `data/raw/matches.csv`
- `data/raw/deliveries.csv`

Download the IPL Complete Dataset (2008–2024) from [Kaggle](https://www.kaggle.com/datasets/patrickb1912/ipl-complete-dataset-20082020), review its license/terms, and place the two input CSVs in `data/raw/`.

Run `python scripts/day1_clean.py` to generate the cleaned files in `data/processed/`. The project ZIP supplied for this repository contains the raw and processed CSVs, but these data files have not yet been uploaded to this GitHub repository.
