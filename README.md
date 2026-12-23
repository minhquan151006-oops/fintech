# Residential Lease Contract Builder

A Streamlit application for drafting residential lease agreements for Vietnamese rental arrangements. It collects landlord and tenant details, property information, rent, deposit, utilities, maintenance and termination terms, then generates a downloadable contract draft with a SHA-256 document digest.

This is a drafting tool, not legal advice or a blockchain deployment. Have the agreement reviewed by a qualified legal professional before use.

## Requirements

- Python 3.9 or later

## Setup

```bash
python -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.txt
streamlit run leasing_app.py
```

On Windows:

```powershell
.venv\Scripts\activate
python -m pip install -r requirements.txt
streamlit run leasing_app.py
```

The app can also be started through the compatibility entry point:

```bash
streamlit run app.py
```

## Tests

```bash
python -m unittest -v test_lease_contract.py
```
