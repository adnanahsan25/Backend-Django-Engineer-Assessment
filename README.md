# Django Fuel Route API

Backend API for the assessment brief:

- Accepts a start and finish location in the USA.
- Calls OpenRouteService for route geometry.
- Uses the attached root CSV: `fuel-prices-for-be-assessment.csv`.
- Computes fuel purchases using 500 mile max range and 10 MPG.
- Keeps external route/geocoding calls to a maximum of 3.

## Install Packages

From the project root:

```powershell
cd C:\Work\python-assessment
python -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install --upgrade pip
python -m pip install -r requirements.txt
```

## Configure API Key

Set the OpenRouteService API key in the terminal before running Django. The
project also contains the assessment key as a local fallback, but environment
configuration is the cleaner way to run it.

```powershell
$env:ORS_API_KEY = "your-openrouteservice-api-key"
```

## Run the API

```powershell
python manage.py runserver
```

Open:

```text
http://127.0.0.1:8000/api/fuel-route/?start_location=40.7128,-74.0060&finish_location=41.8781,-87.6298
```

Coordinates are preferred because they require only one external route API call.
Address/city text is also supported, but it uses geocoding first, so the total
is up to three calls.

## CSV Note

The attached assessment CSV contains truck stop IDs, names, addresses, cities,
states, and retail prices. It does not include latitude/longitude columns, so
the API uses a state-window fallback for this exact file. If `latitude` and
`longitude` columns are added later, the precise route-proximity optimizer will
use them automatically.
