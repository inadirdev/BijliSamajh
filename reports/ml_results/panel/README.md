# Next-hour power across six cities

Source: [LUMS REWD-P](https://lei.lums.edu.pk/datasets/residential-energy-and-weather-data-pakistan.html). The local copy contains 59 unique household IDs, 1 through 59. The inventory includes ten identical Peshawar file pairs. No additional household was synthesized. Raw files and individual predictions stay local.

## Cleaning

Each CSV is hashed before processing. Only the timestamp and normalized Usage (kW) channel enter the panel. Weather, household demographics, generation and individual appliance channels are excluded. Usage is treated as measured power without assuming gross consumption or net grid flow. Input times are treated as local clock times. Invalid timestamps, missing, negative and nonfinite usage are excluded. Identical valid minute readings count once. Conflicting minutes are discarded. An hourly target averages at least 45 distinct valid minutes. Zeros are retained and gaps remain missing.

## Evaluation

Features include 1, 2, 3, 24 and 168 hour lags, trailing averages and dispersion ending before each target, cyclical time features, weekends and city indicators. The complete hourly time grid prevents shifts across gaps. All methods use the same eligible rows. The comparison predicts one hour at a time using observations available up to the previous hour. It does not simulate a multi-hour rollout.

March 2024 validation selects the trained model with lowest pooled MAE after fitting through February. The main test fits through March and evaluates from April through the last eligible timestamp for each household. An additional test excludes the lowest numbered household per city from model fitting and scores that household on later dates. These six households still supply their own lag observations. The separate benchmark compares all fixed algorithms and is a small transfer check. It is not another independent validation of the winner selected using all cities and homes.

See results.json for all counts and metrics. MAE weights hours equally. Macro MAE weights households equally. R squared is a regression statistic, not a percentage accuracy. Different seasonal coverage and consumption levels affect the results. The prior House 1 pilot has a different test set. Comparing its score directly would be misleading.

All three saved estimators were refit on all eligible rows after scoring. Use the ordered features in results.json. Saved prediction files come from the earlier evaluation fits. Do not use the refits to recreate held-out scores. A monthly bill alone lacks the hourly inputs needed for inference.

## Extended comparison

Install requirements-training.txt in the training environment. After the original panel training, run `python -m modules.ml.train_extended` from the project root. It reuses hourly.csv and the three baseline prediction files. Rerun after changing the panel or baseline models.

Each recurrent network reads the last three hourly kW values in order. Its 12 hidden units feed a 24-unit dense layer together with all baseline features. Standardization uses each training partition only. Both networks use Adam, six epochs, batches of 2,048 and smooth L1 loss. XGBoost uses 140 histogram trees of depth six. Seed 42 is fixed. Scores describe rolling one-hour forecasts with prior measurements available, including on held-out homes.

The dashboard reads extended.json when it is at least as recent as results.json. Prediction rows and all-data model artifacts live in data/processed/rewdp. Load a recurrent checkpoint with Forecast(name, len(columns)), restore weights, use eval mode and apply (x - mean) / std in saved column order. Clamp predictions below zero. These refits include the evaluation period and must never be used to reproduce holdout scores.
