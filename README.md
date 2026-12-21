# Zippto Night Owl
Are late-night orders making or losing money? As run today, losing: Rs -21.52 per night order.

- `sql/` cleaning and the 12 questions (DuckDB)
- `analysis.py` answers, experiment, forecast; `report.py` builds the PDF
- `app.py` Streamlit dashboard (reads `data/`)

Run: unzip the dataset into `raw/`, then `pip install -r requirements.txt && python analysis.py && python report.py && streamlit run app.py`
