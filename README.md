# MILP Backend (FastAPI)

## Overview
This repository contains the MILP optimization backend built with FastAPI.  
It fetches ENTSO-E prices, processes PV profiles, and solves MILP optimization problems for day-ahead and intraday markets.

## Requirements
- Python 3.11+
- pip or Poetry
- CBC / GLPK / OR-Tools solver installed
- ENTSO-E API token

## Installation

### 1. Clone repository
```
git clone https://github.com/your-org/milp-backend.git
cd milp-backend
```

### 2. Create virtual environment
```
python -m venv .venv
source .venv/bin/activate
```

### 3. Install dependencies
```
pip install -r requirements.txt
```

### 4. Create `.env`
```
ENTSOE_API_KEY=your_token
DATABASE_URL=sqlite:///./db.sqlite3
ENV=development
```

### 5. Run backend
```
uvicorn app.main:app --reload
```

Backend runs at:
http://localhost:8000

Docs:
http://localhost:8000/docs

## Important Endpoints
- GET /entsoe/dayahead-prices  
- GET /entsoe/intraday-prices  
- POST /optimize/dayahead  
- POST /data/pv-profile  

## Testing
```
pytest
```

## Structure
```
app/
 ├── entsoe/
 ├── optimization/
 ├── routers/
 ├── schemas/
 ├── services/
 └── main.py
```
