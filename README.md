# DriveWorth

**Machine learning: used car and bike pricing for Pakistan**

Used-car pricing for Pakistan, from a 1989 Mehran to this year's Fronx. DriveWorth prices a car from its condition, history and papers, points out where the story does not add up, and tells you what to say when you sit down to agree a price.

![DriveWorth home page with the headline "Know the real price of any car in Pakistan" beside a live price board showing a Toyota Corolla Altis valued by model year.](./assets/driveworth-home.png)

> **Note:** The used-car listings are simulated from a catalogue, not scraped, so the accuracy describes that simulated market and valuations are expert-informed estimates. Real sale prices reported by users are collected to calibrate the model over time.

## What it does

- Price model chosen from Ridge, Random Forest and Gradient Boosting by cross-validation: 96.7% accurate on 22,500 held-out listings, 98.3% within ±10%
- A four-step valuation with twenty plain questions, eight inspection section scores, or the full 135-item inspection checklist; an inspection report PDF fills itself in
- Every result has a price range, a factor-by-factor breakdown, red flags and a bargaining brief
- Deal Check gives a verdict on a seller's asking price with an opening offer and a walk-away price
- Five-year price forecast with sell or hold advice, side-by-side compare and a market overview
- A car-savvy chat assistant on the site and on WhatsApp that understands Roman Urdu questions and nicknames
- Cars and bikes, with a live price board on the home page

## Screenshots

| Valuation | Deal Check |
| --- | --- |
| ![Valuation](./assets/driveworth-1.png) | ![Deal Check](./assets/driveworth-2.png) |

| Compare | Market |
| --- | --- |
| ![Compare](./assets/driveworth-3.png) | ![Market](./assets/driveworth-4.png) |

## Architecture

```mermaid
flowchart LR
  U[Buyer / seller] --> UI[React app<br/>valuation · deal check · garage]
  WA[WhatsApp] --> BOT[WhatsApp bot]
  UI --> API[Flask API]
  BOT --> API
  API --> VAL[Valuation model<br/>gradient boosting, scikit-learn]
  CAT[Pakistan car + bike catalogue] --> VAL
  MKT[Market calibration<br/>listing prices] --> VAL
  API --> PDF[Inspection report<br/>PDF parsing]
  API --> CHAT[AI chat<br/>rules first, self-hosted LLM for open questions]
  API --> DB[(SQLite<br/>accounts · garage)]
```

## Tech stack

Python · scikit-learn · pandas · Gradient Boosting · LLM chat assistant · WhatsApp Cloud API · Flask · SQLite · React

## What's in this repository

The core of the system: feature engineering, the simulated market and model training, market calibration, the inspection report and auction sheet readers, and the tests.

| File | What it does |
| --- | --- |
| `valuation.py` | Feature engineering shared by training and serving, including the inspection sections and their price weights |
| `generate_dataset.py` | Builds the simulated market: 150,000 used-car listings from the catalogue, each with an inspection report |
| `train_model.py` | Compares Ridge, Random Forest and Gradient Boosting with 5-fold cross-validation, then trains 10th/90th percentile models for the price range |
| `market_calibration.py`, `market_fit.py` | Pull the model's prices onto real PakWheels asking prices, model by model and year by year |
| `anchors.py` | One typical-condition price per version and model year, the base every valuation stands on |
| `market_feedback.py` | Learns from real prices that users report |
| `inspection_items.py` | The full CarSure checklist: every line item, its options and what each scores |
| `quick_check.py` | The 20-question inspection for sellers who don't have a report |
| `report_parser.py` | Reads a CarSure inspection PDF, from its text layer or by OCR, and measures the section bars |
| `auction_sheet.py` | Turns a Japanese auction sheet's grades and body codes into a price effect |
| `insights.py` | Red flags where the figures someone typed contradict each other |
| `bikes.py` | The same approach for motorcycles |
| `tests/` | Tests for the checklist scoring, quick check, auction sheet and report parser |
| `models/metrics.json` | Model comparison and hold-out scores for cars and bikes |

Not in this repo: the web app, the car and bike catalogue (`pk_catalog*.py`, so the code here does not run on its own), the React frontend, the chat assistants, deployment and the data. If you're hiring and want to see the rest, email me (the address is on my profile) and I'll walk you through the whole system on a call.

The code is here to read and review, not to reuse. See [LICENSE](LICENSE).

© 2026 Wasil Nadeem. All rights reserved.
