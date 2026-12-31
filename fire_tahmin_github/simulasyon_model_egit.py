"""Kurgu proses senaryolariyla sadece gosterim icin XGBoost modeli egitir."""
from pathlib import Path
import joblib
import numpy as np
from sklearn.metrics import mean_absolute_error
from sklearn.model_selection import train_test_split
from xgboost import XGBRegressor

rng = np.random.default_rng(42)
n = 9000
stock = rng.integers(0, 3, n)
machine = rng.integers(0, 3, n)
dt = rng.uniform(-12, 12, n)
dp = rng.uniform(-1.3, 1.3, n)
dm = rng.uniform(-1.0, 2.2, n)
x = np.column_stack((dt, dp, dm, stock, machine))
# Tamamen sentetik senaryo: bunlar uretim recetesi veya gercek olcum degildir.
y = (1.25 + .035 * dt**2 + .75 * np.abs(dp) + 1.05 * np.maximum(dm, 0)
     + np.array([0., .15, .3])[stock]
     + np.where((stock == 2) & (machine == 0), .4, 0)
     + rng.normal(0, .07, n))
train_x, test_x, train_y, test_y = train_test_split(x, y, test_size=.2, random_state=42)
model = XGBRegressor(n_estimators=220, max_depth=5, learning_rate=.06,
                     objective='reg:squarederror', n_jobs=2, random_state=42)
model.fit(train_x, train_y)
joblib.dump(model, Path(__file__).resolve().parent / 'simulasyon_xgb.pkl')
print('Sentetik test MAE:', round(mean_absolute_error(test_y, model.predict(test_x)), 4))
